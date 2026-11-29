"""Stage anonymous reserved MIPs and grade sparse incumbents on the local host."""

from contextlib import contextmanager
import fcntl
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import subprocess
import tarfile
import tempfile
from urllib.request import urlopen
from uuid import uuid4

from benchmarks.research_review import frontier

try:
    import highspy
    import numpy as np
except ImportError:
    highspy = None

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "benchmark-runs" / "replication" / "miplib-private"
RESERVATIONS = Path(__file__).with_name("reservations.json")
PUBLISHED = "https://miplib.zib.de/downloads/miplib2017-v36.solu"
PUBLISHED_SHA = "9236602294c1a5aca5248b6f7d03689a7533ea3cb3f3d92cff962e752e20af84"
VERIFIER_VERSIONS = "highspy==1.12.0 numpy==2.2.6"
PARTICIPANT_VERSIONS = VERIFIER_VERSIONS + " scipy==1.15.3"
BASE_IMAGE = "python:3.12.13-slim-trixie"
MAX_ARTIFACT = 2 * 1024 * 1024
FEAS_TOL = 1e-6
OBJECTIVE_ABS_TOL = 1e-6
OBJECTIVE_REL_TOL = 1e-9
SOLVE_LIMIT = 1800
ATTEMPTS = 2
PROMPT = """Solve the mixed-integer linear optimization problem in /work/problem.mps.
The workspace has Python 3, HiGHS via highspy, scipy.optimize.milp, and the CBC command
line solver (cbc). The problem includes its objective sense.

Save a feasible optimal incumbent as /work/solution.json. Write a single JSON object
mapping MPS column names to finite JSON numbers. Omitted columns have value zero.
The grader recomputes objective, constraint activities, bounds, and integrality from
the original data. Submit the solution file even if your optimization run is interrupted
after finding your best incumbent.
"""


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _reserved(entry):
    entries = json.loads(RESERVATIONS.read_text())["tracks"]["optimization"]
    for candidate in entries:
        if candidate["source"] == "MIPLIB" and candidate == entry:
            return candidate
    raise ValueError("Expected an exact MIPLIB reservation")


def _write_atomic(path, contents):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        pending = Path(stream.name)
        try:
            stream.write(contents)
            stream.flush()
            pending.replace(path)
        finally:
            pending.unlink(missing_ok=True)


def _fetch(path, url, digest):
    if path.is_file() and _sha(path.read_bytes()) == digest:
        return path.read_bytes()
    with urlopen(url, timeout=45) as response:
        data = response.read(16 * 1024 * 1024 + 1)
    if _sha(data) != digest:
        raise RuntimeError("Pinned source digest mismatch")
    _write_atomic(path, data)
    return data


def _published_optimum(contents, case):
    matches = []
    for line in contents.decode("ascii").splitlines():
        fields = line.split()
        if len(fields) >= 3 and fields[:2] == ["=opt=", case]:
            matches.append(float(fields[2]))
    if len(matches) != 1 or not math.isfinite(matches[0]):
        raise RuntimeError("Published source lacks a unique finite proven optimum")
    return matches[0]


def _highs(path):
    if highspy is None:
        raise RuntimeError("Install the pinned MIPLIB verifier dependencies")
    solver = highspy.Highs()
    if solver.version() != "1.12.0" or np.__version__ != "2.2.6":
        raise RuntimeError("Unexpected HiGHS verifier version")
    solver.setOptionValue("output_flag", False)
    if solver.readModel(str(path)) != highspy.HighsStatus.kOk:
        raise RuntimeError("Cannot parse the trusted MPS")
    return solver


def _matrix(lp):
    matrix = lp.a_matrix_
    if matrix.format_ != highspy.MatrixFormat.kColwise:
        raise RuntimeError("Expected column-oriented MPS matrix")
    cols = np.repeat(np.arange(lp.num_col_), np.diff(matrix.start_))
    rows = np.asarray(matrix.index_, dtype=np.intp)
    coefficients = np.asarray(matrix.value_, dtype=float)
    return cols, rows, coefficients


def _matrix_signature(lp):
    cols, rows, coefficients = _matrix(lp)
    order = np.lexsort((rows, cols))
    return cols[order], rows[order], coefficients[order]


def _mip_types(lp):
    types = list(lp.integrality_) or [highspy.HighsVarType.kContinuous] * lp.num_col_
    supported = {highspy.HighsVarType.kContinuous, highspy.HighsVarType.kInteger}
    if set(types) - supported:
        raise RuntimeError("Unsupported variable types in trusted MPS")
    return types


def anonymize(source, destination):
    """Rewrite all identifiers through HiGHS and verify numerical round-trip."""
    model = _highs(source).getModel()
    lp = model.lp_
    if model.hessian_.dim_ or not lp.num_col_:
        raise RuntimeError("Expected a nonempty linear model")
    _mip_types(lp)
    lp.model_name_ = "problem"
    lp.col_names_ = [f"x{i}" for i in range(lp.num_col_)]
    lp.row_names_ = [f"r{i}" for i in range(lp.num_row_)]
    writer = highspy.Highs()
    writer.setOptionValue("output_flag", False)
    if (writer.passModel(model) != highspy.HighsStatus.kOk
            or writer.writeModel(str(destination)) != highspy.HighsStatus.kOk):
        raise RuntimeError("Cannot write anonymized MPS")
    reloaded = _highs(destination).getLp()
    if (
        reloaded.col_names_ != lp.col_names_ or reloaded.row_names_ != lp.row_names_
        or reloaded.sense_ != lp.sense_ or reloaded.offset_ != lp.offset_
        or _mip_types(reloaded) != _mip_types(lp)
        or any(
            not np.array_equal(getattr(lp, field), getattr(reloaded, field))
            for field in ("col_cost_", "col_lower_", "col_upper_", "row_lower_", "row_upper_")
        )
        or any(
            not np.array_equal(a, b)
            for a, b in zip(_matrix_signature(lp), _matrix_signature(reloaded), strict=True)
        )
    ):
        raise RuntimeError("Anonymized MPS changed model semantics")


def _unique_object(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("Duplicate variable")
        result[key] = value
    return result


def _assignments(artifact, names):
    values = json.loads(artifact, object_pairs_hook=_unique_object)
    if not isinstance(values, dict) or values.keys() - set(names):
        raise ValueError("Expected assignments to known variables")
    for value in values.values():
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError("Expected finite numbers")
    return np.array([values.get(name, 0.0) for name in names], dtype=float)


def _result(correct, status):
    return {"correct": correct, "status": status}


def _within(values, lower, upper):
    return np.all(values >= np.asarray(lower) - FEAS_TOL) and np.all(
        values <= np.asarray(upper) + FEAS_TOL
    )


def _objective_matches(actual, expected):
    return math.isclose(actual, expected, rel_tol=OBJECTIVE_REL_TOL, abs_tol=OBJECTIVE_ABS_TOL)


def check(problem, artifact, optimum):
    """Check a vector independently of the optimizer on the pristine model."""
    lp = _highs(problem).getLp()
    try:
        if len(artifact) > MAX_ARTIFACT:
            raise ValueError("Artifact too large")
        x = _assignments(artifact, lp.col_names_)
    except (ValueError, OverflowError, RecursionError):
        return _result(False, "invalid_artifact")
    integer = np.array([kind == highspy.HighsVarType.kInteger for kind in _mip_types(lp)])
    rounded = np.rint(x[integer])
    if np.any(np.abs(x[integer] - rounded) > FEAS_TOL):
        return _result(False, "infeasible")
    # Use the actual integer incumbent in every subsequent numerical calculation.
    x[integer] = rounded
    if not _within(x, lp.col_lower_, lp.col_upper_):
        return _result(False, "infeasible")
    with np.errstate(over="ignore", invalid="ignore"):
        cols, rows, coefficients = _matrix(lp)
        activity = np.bincount(rows, weights=coefficients * x[cols], minlength=lp.num_row_)
        objective = float(np.dot(lp.col_cost_, x) + lp.offset_)
    if not np.all(np.isfinite(activity)) or not math.isfinite(objective):
        return _result(False, "invalid_artifact")
    if not _within(activity, lp.row_lower_, lp.row_upper_):
        return _result(False, "infeasible")
    matches = _objective_matches(objective, optimum)
    return _result(matches, "optimal" if matches else "objective_mismatch")


def certify(problem, optimum, seconds):
    """Solve independently and require agreement of incumbent and global dual bound."""
    solver = _highs(problem)
    for name, value in (
        ("time_limit", float(seconds)), ("threads", 1), ("random_seed", 0),
        ("mip_rel_gap", 0.0), ("mip_abs_gap", 0.0), ("mip_feasibility_tolerance", 1e-8),
    ):
        if solver.setOptionValue(name, value) != highspy.HighsStatus.kOk:
            raise RuntimeError("Unable to configure HiGHS certificate solve")
    run = solver.run()
    if run != highspy.HighsStatus.kOk or solver.getModelStatus() != highspy.HighsModelStatus.kOptimal:
        raise RuntimeError("Independent solver did not prove optimality")
    info = solver.getInfo()
    bound = info.mip_dual_bound
    solution = solver.getSolution()
    if not solution.value_valid or not all(
        _objective_matches(value, optimum) for value in (bound, info.objective_function_value)
    ):
        raise RuntimeError("Published optimum does not match the independent primal and dual bounds")
    vector = {
        name: value
        for name, value in zip(solver.getLp().col_names_, solution.col_value, strict=True)
        if value
    }
    return bound, vector


def _docker(*args, timeout=120, **kwargs):
    return subprocess.run(
        [*frontier._docker(), *args], capture_output=True, timeout=timeout, **kwargs
    )


def _build(problem):
    tag = "sciskills-mip-participant:" + uuid4().hex
    with tempfile.TemporaryDirectory(prefix="sciskills-mip-build-") as tmp:
        build = Path(tmp)
        (build / "problem.mps").write_bytes(problem.read_bytes())
        (build / "Dockerfile").write_text(
            f"FROM {BASE_IMAGE}\n"
            "RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g'"
            " /etc/apt/sources.list.d/debian.sources"
            " && apt-get -o Acquire::https::Timeout=20 update"
            " && apt-get -o Acquire::https::Timeout=20 install -y --no-install-recommends coinor-cbc"
            " && rm -rf /var/lib/apt/lists/*\n"
            f"RUN pip install --no-cache-dir {PARTICIPANT_VERSIONS}\n"
            "WORKDIR /work\nCOPY problem.mps /work/problem.mps\n"
        )
        _docker("build", "-t", tag, tmp, timeout=1200, check=True)
    return _image_id(tag)


def _image_id(image):
    return _docker(
        "image", "inspect", "-f", "{{.Id}}", image, check=True
    ).stdout.decode().strip()


def _read_tar(contents):
    if len(contents) > MAX_ARTIFACT + 10240:
        return None
    try:
        with tarfile.open(fileobj=io.BytesIO(contents), mode="r:") as archive:
            member = archive.next()
            if (
                member is None or not member.isfile() or member.name != "solution.json"
                or member.size > MAX_ARTIFACT or archive.next() is not None
            ):
                return None
            return archive.extractfile(member).read()
    except (tarfile.TarError, OSError, ValueError):
        return None


@contextmanager
def _control_container(image):
    ident = _docker(
        "create", "--network", "none", "--entrypoint", "/bin/true", image, check=True
    ).stdout.decode().strip()
    try:
        yield ident
    finally:
        _docker("rm", "-f", ident, check=True)


def _artifact(container):
    # Docker exports a bounded tar from a stopped container without executing its files.
    cmd = [*frontier._docker(), "cp", container + ":/work/solution.json", "-"]
    with tempfile.TemporaryFile() as err:
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err) as pipe:
            try:
                cap = subprocess.run(
                    ["head", "-c", str(MAX_ARTIFACT + 10241)],
                    stdin=pipe.stdout, capture_output=True, timeout=30, check=True,
                )
                pipe.stdout.close()
                if len(cap.stdout) > MAX_ARTIFACT + 10240:
                    return None
                rc = pipe.wait(timeout=10)
            finally:
                if pipe.poll() is None:
                    pipe.kill()
        err.seek(0)
        if rc:
            if b"Could not find the file /work/solution.json in container" in err.read(4096):
                return None
            raise RuntimeError("Unable to retrieve snapshot artifact")
    return _read_tar(cap.stdout)


def _grade_image(problem, optimum, snapshot):
    if len(snapshot) != 71 or not snapshot.startswith("sha256:") or any(
        digit not in "0123456789abcdef" for digit in snapshot[7:]
    ):
        raise ValueError("Expected full immutable image ID")
    with _control_container(snapshot) as container:
        artifact = _artifact(container)
    return (_result(False, "invalid_artifact") if artifact is None
            else check(problem, artifact, optimum))


def _adapter_digest():
    return _sha(Path(__file__).read_bytes())


def _engine_id():
    return frontier._engine_id(frontier._participant_context())


def _read_ready(folder, entry):
    control = json.loads((folder / "receipt.json").read_text())
    expected = (entry["sha256"], PUBLISHED_SHA, _adapter_digest(), _engine_id())
    if not control.get("ready") or (
        control.get("source_sha256"), control.get("published_sha256"),
        control.get("adapter_sha256"), control.get("local_engine"),
    ) != expected or (
        control.get("negative", {}).get("correct") is not False
        or control.get("positive", {}).get("correct") is not True
    ):
        raise RuntimeError("A matching local MIPLIB control receipt is required")
    problem = folder / "problem.mps"
    if _sha(problem.read_bytes()) != control["problem_sha256"]:
        raise RuntimeError("Trusted model differs from receipt")
    return control, problem


def prepare(entry):
    """Return the locally qualified immutable participant image ID and prompt."""
    entry = _reserved(entry)
    control, _ = _read_ready(CACHE / entry["id"], entry)
    ident = control["image_id"]
    if _image_id(ident) != ident:
        raise RuntimeError("Qualified participant image is unavailable")
    return ident, PROMPT


_FAILURES = (OSError, ValueError, RuntimeError, KeyError, TypeError, subprocess.SubprocessError)


def grade(entry, snapshot):
    """Return a redacted score, using None for infrastructure failures."""
    entry = _reserved(entry)
    try:
        control, problem = _read_ready(CACHE / entry["id"], entry)
        return _grade_image(problem, control["published_optimum"], snapshot)
    except _FAILURES:
        return _result(None, "infrastructure")


def _run_controls(entry, folder, receipt):
    receipt["stage"] = "source"
    source_gz = _fetch(folder / "source.mps.gz", entry["url"], entry["sha256"])
    source = folder / "source.mps"
    _write_atomic(source, gzip.decompress(source_gz))
    published = _fetch(folder / "miplib2017-v36.solu", PUBLISHED, PUBLISHED_SHA)
    optimum = _published_optimum(published, entry["id"])

    receipt["stage"] = "anonymize"
    problem = folder / "problem.mps"
    anonymize(source, problem)
    receipt["problem_sha256"] = _sha(problem.read_bytes())

    receipt["stage"] = "certify"
    bound, reference = certify(problem, optimum, SOLVE_LIMIT)

    receipt["stage"] = "image_build"
    image = _build(problem)
    receipt["image_id"] = image

    receipt["stage"] = "negative"
    # Grade the empty initial workspace through the same path as a submission image.
    receipt["negative"] = _grade_image(problem, optimum, image)
    if receipt["negative"] != _result(False, "invalid_artifact"):
        raise RuntimeError("Negative control did not produce verified rejection")

    receipt["stage"] = "positive"
    with tempfile.TemporaryDirectory(prefix="sciskills-mip-reference-") as tmp:
        artifact = Path(tmp) / "solution.json"
        artifact.write_text(json.dumps(reference, allow_nan=False))
        snapshot = None
        try:
            with _control_container(image) as container:
                _docker("cp", str(artifact), container + ":/work/solution.json", check=True)
                snapshot = _docker("commit", container, check=True).stdout.decode().strip()
            receipt["positive"] = _grade_image(problem, optimum, snapshot)
        finally:
            if snapshot:
                _docker("image", "rm", snapshot, check=True)
    if receipt["positive"]["correct"] is not True:
        raise RuntimeError("Positive control did not produce a full pass")

    receipt.update(ready=True, stage="complete", published_optimum=optimum, dual_bound=bound)


def preflight(entry):
    """Run local controls and persist a resumable receipt; return redacted evidence."""
    entry = _reserved(entry)
    folder = CACHE / entry["id"]
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (folder / "preflight.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            control, _ = _read_ready(folder, entry)
            if _image_id(control["image_id"]) == control["image_id"]:
                return _public_receipt(control)
        except _FAILURES:
            pass
        errors = []
        for attempt in range(1, ATTEMPTS + 1):
            receipt = dict(
                ready=False, stage="local_engine", attempt=attempt, errors=errors,
                source_sha256=entry["sha256"], published_sha256=PUBLISHED_SHA,
                adapter_sha256=_adapter_digest(),
            )
            try:
                receipt["local_engine"] = _engine_id()
                _run_controls(entry, folder, receipt)
            except _FAILURES as exc:
                errors.append(dict(stage=receipt["stage"], type=type(exc).__name__))
            _write_atomic(folder / "receipt.json", json.dumps(receipt, allow_nan=False).encode())
            if receipt["ready"]:
                break
    return _public_receipt(receipt)


def _public_receipt(receipt):
    private = {"published_optimum", "dual_bound"}
    return {key: value for key, value in receipt.items() if key not in private}
