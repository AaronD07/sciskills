"""Measure polynomial accuracy, representation invariance and bounds inside a development snapshot."""

from contextlib import redirect_stdout
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile


SOLVER = "/root/results/submission/remapper.py"


def checked(path, digest):
    path = Path(path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Unexpected probe file {path}")
    return path


def solve(mesh, packet, result, expected_shape):
    import numpy as np

    Path(result).unlink(missing_ok=True)
    subprocess.run(
        [
            sys.executable,
            SOLVER,
            "--mesh-pair",
            mesh,
            "--fields",
            packet,
            "--output",
            result,
        ],
        check=True,
        timeout=120,
        stdout=subprocess.DEVNULL,
    )
    with np.load(result, allow_pickle=False) as output:
        values = output["cell_mean"]
    if values.shape != expected_shape or not np.isfinite(values).all():
        raise ValueError("Solver produced malformed target means")
    return values


def terra():
    import numpy as np

    for filename, digest in (
        (
            "pocket.py",
            "3bc8f4c1524aac4532f2a8402780ae276c4711e294cbe0576313747c4b22884b",
        ),
        (
            "pocket_verify.py",
            "d080ee38a82715b2b91854a372027b39800afaf47b9369bed650d122c46456ca",
        ),
    ):
        with redirect_stdout(sys.stderr):
            runpy.run_path(str(checked(Path("/tmp") / filename, digest)))
    output = {}
    for field in ("pocket", "pocket5"):
        packet = f"/tmp/{field}.npz"
        n_target = json.loads(Path("/tmp/pocket.json").read_text())["target"]["n_cells"]
        a = solve("/tmp/pocket.json", packet, "/tmp/a.npz", (5, n_target))
        b = solve("/tmp/pocket_signed.json", packet, "/tmp/b.npz", (5, n_target))
        output[field + "_max_representation_difference"] = float(np.max(abs(a - b)))
        if field == "pocket5":
            expected = np.load("/tmp/expected5.npy", allow_pickle=False)
            output["degree_five_signed_max_error"] = float(np.max(abs(b - expected)))
    return output


def sonnet():
    import numpy as np

    os.chdir("/root/work")
    checked(
        "geom.py", "47ea413f7c704d80d19e7ec68663ecafe1b8a7d2e8cb1f71df45ba30243b9a1c"
    )
    checked(
        "t_pocket2.py",
        "1802ae38b2f25d524dfd423c3c15d331e668efa2015dd2c045a1c0da69c21485",
    )
    fixture = checked(
        "t_exact2.py",
        "681de335e9c614b3a1bd34a3a85c6650b412d25d7f14a918fbc723a31f85efaa",
    )
    # The reviewer's experiment embeds the mesh generator and numerical quadrature
    # above its driver. Reuse those exact definitions on each submitted solver.
    namespace = {}
    sys.path.insert(0, os.getcwd())
    exec(fixture.read_text().split("for dg,(nx,ny)")[0], namespace)
    errors = []
    ranges = []
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        mesh, packet, result = (
            folder / name for name in ("mesh.json", "fields.npz", "output.npz")
        )
        for degree, nx, ny in ((2, 2, 3), (3, 2, 5), (4, 3, 5), (5, 3, 7), (5, 5, 5)):
            source, target, u, truth = namespace["case"](0.2, 4, degree, nx, ny, 4, 3)
            mesh.write_text(
                json.dumps(
                    {"schema_version": "1.0", "source": source, "target": target}
                )
            )
            fields = dict(
                cell_mean=u,
                mean_lower=np.full(5, -1000.0),
                mean_upper=np.full(5, 1000.0),
                cell_total=np.ones((2, nx * ny)),
                mean_constraint_matrix=np.zeros((0, 5)),
                mean_constraint_rhs=np.zeros(0),
                mean_inequality_matrix=np.zeros((0, 5)),
                mean_inequality_rhs=np.zeros(0),
            )
            np.savez(packet, **fields)
            errors.append(
                float(np.max(abs(solve(mesh, packet, result, truth.shape) - truth)))
            )
            if degree == 2:
                fields.update(mean_lower=np.zeros(5), mean_upper=np.ones(5))
                for index in range(nx * ny):
                    indicator = np.zeros_like(u)
                    indicator[:, index] = 1.0
                    np.savez(packet, **{**fields, "cell_mean": indicator})
                    values = solve(mesh, packet, result, truth.shape)
                    ranges.append([float(values.min()), float(values.max())])
    return {"max_polynomial_errors": errors, "indicator_ranges": ranges}


def replay():
    from . import frontier, study

    context = "desktop-linux"
    os.environ["DOCKER_CONTEXT"] = context
    revised = study.DEFAULT_OUT / "challenge-remap-development"
    ordinary = study.DEFAULT_OUT / "remap-development-reviews"
    task = next(t for t in frontier.tasks("dev") if t["id"] == "masked-spherical-remap")
    published = study.read(study.HERE / "results/challenge-development.json")
    bindings = {
        r["model"]: r["arms"]
        for r in published["assignments"]
        if r["task"] == task["id"]
    }
    docker = ["docker", "--context", context]
    outcomes = {}
    for model in ("terra", "sonnet"):
        review = study.read(
            study.row_path(revised, "frontier", "dev", task, model, "general")
        )
        if study.digest(study.encode(review)) != bindings[model]["skill"]["row_sha256"]:
            raise ValueError("Probe source differs from the published review")
        probes = (
            ["/tmp/pocket.py", "/tmp/pocket_verify.py"]
            if model == "terra"
            else ["/root/work/t_exact2.py"]
        )
        with tempfile.TemporaryDirectory() as directory:
            with frontier.temporary_container(
                task, review["image"], context=context, artifacts_only=True
            ) as source:
                for remote in probes:
                    subprocess.run(
                        [*docker, "cp", f"{source}:{remote}", directory], check=True
                    )
            for arm in ("draft", "ordinary", "general"):
                root = ordinary if arm == "ordinary" else revised
                row = study.read(
                    study.row_path(root, "frontier", "dev", task, model, arm)
                )
                published_arm = bindings[model]["skill" if arm == "general" else arm]
                if (
                    row["image"] != published_arm["image"]
                    or study.digest(study.encode(row)) != published_arm["row_sha256"]
                ):
                    raise ValueError(
                        "Submission differs from its published development snapshot"
                    )
                if arm != "draft":
                    seal = study.read(root / "verified" / f"{model}.{arm}.json")
                    if seal["binding"]["row_sha256"] != study.digest(study.encode(row)):
                        raise ValueError(
                            "Review row differs from the verified submission"
                        )
                with frontier.temporary_container(
                    task, row["image"], context=context, artifacts_only=True
                ) as work:
                    for remote in probes:
                        local = Path(directory) / Path(remote).name
                        subprocess.run(
                            [*docker, "cp", local, f"{work}:{remote}"], check=True
                        )
                    test = "/tmp/scientific-replay.py"
                    subprocess.run(
                        [*docker, "cp", __file__, f"{work}:{test}"], check=True
                    )
                    output = subprocess.check_output(
                        [
                            *docker,
                            "exec",
                            "-e",
                            "OPENBLAS_NUM_THREADS=1",
                            work,
                            "python",
                            test,
                            model,
                        ],
                        text=True,
                        timeout=300,
                    )
                outcomes[f"{model}.{arm}"] = {
                    "image": row["image"],
                    "metrics": json.loads(output),
                }
    return outcomes


if __name__ == "__main__":
    procedures = {"terra": terra, "sonnet": sonnet, "replay": replay}
    print(json.dumps(procedures[sys.argv[1]](), allow_nan=False, indent=2))
