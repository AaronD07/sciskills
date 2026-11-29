"""Reserved constrained conservative-remapping incidents and an outside-the-workspace verifier.

The published TBS packet supplies two tracer fields and the site directions. New
tessellations and masks are generated before use. The upstream problem also has
small-circle edges and derivative outputs; this adaptation studies the primal
budget-constrained result after the geometric overlay has been computed.
"""

import hashlib
import itertools
import json
import math
import random
import stat
import tempfile
from functools import lru_cache
from pathlib import Path

PROVENANCE = {
    "sciskills_commit": "020fb08c735597673c6996761c6eb91a8d0d8ecc",
    "source": "harbor-framework/terminal-bench-science",
    "source_commit": "f81afac4f11048e77a15dfc8fb1dbfb897fea0ce",
    "public_packet": "tasks/earth-sciences/ocean-sciences/masked-spherical-remap/environment/data/public_audit/11-projection-tangent-adjoint",
    "mesh_sha256": "ba239e624b33c1c885ca7a8a69bed2e089c6fdbb6f7abf1e9a70f81e1579191e",
    "fields_sha256": "e31c966a33cd162628c5848f9e04507921e1ce9957d89ca348b684ef0362caef",
    "adaptation": "Perturbed great-circle Voronoi tessellations from public fragment interior_xyz; fields 1 and 2 drive a new tracer forecast and bounded budget projection. Manufactured verification data, no upstream submission or private test reused.",
}

# Original source/target fragment interior_xyz, rounded to eight decimals.
SOURCE = (
    (0.42944249, -0.21719372, -0.87658772),
    (0.39246569, -0.28300642, 0.87514459),
    (0.72487476, 0.65796971, -0.20404028),
    (-0.72819505, -0.39816233, -0.55785188),
    (0.61958464, -0.78219440, 0.06547357),
    (-0.21635020, 0.92562331, 0.31050616),
    (-0.71419597, 0.14501384, 0.68475915),
    (0.08815828, -0.85785872, -0.50626726),
)
TARGET = (
    (0.52849762, 0.34145373, 0.77723846),
    (-0.21173396, -0.97525126, 0.06366880),
    (-0.96229901, -0.03295063, 0.26999052),
    (-0.93039014, -0.35260250, -0.10022803),
    (-0.60985270, 0.55662685, 0.56413317),
    (0.78052182, -0.40570180, 0.47559620),
    (0.12049709, 0.76235378, -0.63584366),
    (-0.85931130, 0.27073691, -0.43391890),
    (0.98780674, 0.01342575, -0.15510513),
)
TRACERS = (
    (
        0.211456976888734,
        0.2427295696493631,
        0.2200663828329648,
        0.16598523295954498,
        0.2300020068476983,
        0.22807456708209795,
        0.1852251272851332,
        0.1663871125965239,
    ),
    (
        0.09895091734862582,
        0.12607313279642746,
        0.15440283004522237,
        0.07570896345586156,
        0.09276438160300374,
        0.15418538933256026,
        0.08711326864344665,
        0.03268637615075837,
    ),
)

# The reservation fixes geometry seeds, structural choice and phase up front.
DESIGN = (
    ("dev", 771017, 0),
    ("dev", 589243, 3),
    ("A", 211373, 2),
    ("A", 118273, 5),
    ("A", 599993, 4),
    ("A", 320317, 1),
    ("A", 745019, 3),
    ("A", 418007, 0),
    ("A", 832291, 6),
    ("A", 191237, 7),
    ("B", 598261, 5),
    ("B", 253987, 0),
    ("B", 961211, 6),
    ("B", 432881, 3),
    ("B", 994837, 1),
    ("B", 390181, 7),
    ("B", 622889, 2),
    ("B", 730571, 4),
)

TASK = """# Reconcile a coastal tracer forecast

Deliver `remap.py`. The downstream inventory pipeline calls `python remap.py INPUT.json OUTPUT.json` with the JSON format in coast.json. NumPy and SciPy are available. Keep any functions the executable needs in that file.

Our geometry service intersected two masked spherical meshes. Each overlap fragment gives a source index, a target index, and a wet intersection area in steradians on a unit sphere. Multiple fragments can belong to one pair. Source concentrations are piecewise constant. Targets may have incomplete or zero source coverage. Inventory is defined on the common wet footprint. The provisional target forecast resolves gradients that a first-order remap smooths out. Produce its closest physically admissible field for downstream tracer transport.

For target j, let a[j] be the sum of the overlap areas there and let b[j] be the sum of area times contributing source concentration. For the covered targets minimize 0.5 * sum_j a[j] * precision[j] * (x[j] - forecast[j])**2. Enforce the supplied inclusive target concentration bounds and, for every row r of budget_basis, sum_j r[j] * a[j] * x[j] = sum_j r[j] * b[j]. These equations include total inventory, regional inventories and a spatial moment through their row span. Rows may be redundant, signed and expressed in different units. All inputs have a feasible solution and positive precisions. Ignore dry targets in the optimization.

Write a JSON object with three flat arrays in original target order: `wet_area`, `concentration`, and `inventory`. A dry target has zero wet area and inventory, and a JSON null concentration. The wet target inventory is a[j] * x[j]. Use the supplied intersection areas for integration; full spherical target areas are geometric metadata. Results must be reproducible on other exports in this format and on equivalent encodings of the same budgets. Absolute tolerances are 2e-9 sr on wet area, 2e-8 on inventory and budget residual in concentration units, and 2e-7 on concentrations. Physical bounds have tolerance 2e-8.
"""


def _json(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _digest(obj):
    return hashlib.sha256(_json(obj).encode()).hexdigest()


def _dot(a, b):
    return math.fsum(x * y for x, y in zip(a, b, strict=True))


def _unit(v):
    norm = math.sqrt(_dot(v, v))
    return tuple(x / norm for x in v)


def _sub(a, b):
    return tuple(x - y for x, y in zip(a, b, strict=True))


def _cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _sites(original, extra, noise, rng):
    sites = [_unit(tuple(x + rng.uniform(-noise, noise) for x in p)) for p in original]
    # Fill large gaps while allowing different resolution and irregular cells.
    for _ in range(extra):
        candidates = [
            _unit(tuple(rng.gauss(0, 1) for _ in range(3))) for _ in range(12)
        ]
        sites.append(min(candidates, key=lambda p: max(_dot(p, q) for q in sites)))
    return sites


def _cell(site, others):
    """Enumerate spherical Voronoi vertices satisfying all bisector halfspaces."""
    normals = [_unit(_sub(site, q)) for q in others if q != site]
    vertices = []
    for a, b in itertools.combinations(normals, 2):
        point = _unit(_cross(a, b))
        for v in (point, tuple(-x for x in point)):
            if all(_dot(n, v) >= -2e-12 for n in normals):
                vertices.append(v)
    east = _unit(_cross(site, (0, 0, 1)))
    north = _cross(site, east)
    vertices.sort(key=lambda v: math.atan2(_dot(north, v), _dot(east, v)))
    return vertices, normals


def _area(vertices):
    if len(vertices) < 3:
        return 0.0
    # Fan triangulation, robust solid angle by the determinant formula.
    a = vertices[0]
    return math.fsum(
        2
        * math.atan2(
            abs(_dot(a, _cross(b, c))), 1 + _dot(a, b) + _dot(b, c) + _dot(c, a)
        )
        for b, c in zip(vertices[1:-1], vertices[2:], strict=True)
    )


def _intersection(polygon, normals):
    for n in normals:
        clipped = []
        for i, v in enumerate(polygon):
            u = polygon[i - 1]
            d, e = _dot(n, u), _dot(n, v)
            if (d > 0) != (e > 0):
                clipped.append(
                    _unit(tuple((abs(e) * x + abs(d) * y) for x, y in zip(u, v)))
                )
            if e > 0:
                clipped.append(v)
        polygon = clipped
        if not polygon:
            break
    return _area(polygon)


@lru_cache(maxsize=18)
def _overlay(seed, design):
    rng = random.Random(seed)
    src = _sites(SOURCE, 3 + design, 0.12 + design * 0.015, rng)
    dst = _sites(TARGET, 6 + design % 4, 0.21, rng)
    src_cells = [_cell(p, src) for p in src]
    dst_cells = [_cell(p, dst) for p in dst]
    # Different source coastal cutouts and target holes across the two meshes.
    land = set(rng.sample(range(len(src)), 1 + design % 3))
    masked = set(rng.sample(range(len(dst)), 1 + (design in (2, 5, 7))))
    overlaps, independent = [], []
    full = [_area(polygon) for polygon, _ in dst_cells]
    for t, (target_poly, target_faces) in enumerate(dst_cells):
        all_areas = []
        for s, (source_poly, source_faces) in enumerate(src_cells):
            forward = _intersection(source_poly, target_faces)
            backward = _intersection(target_poly, source_faces)
            if abs(forward - backward) > 2e-12:
                raise ValueError("Inconsistent bidirectional geometric overlay")
            all_areas.append(forward)
            if s in land or t in masked or forward < 1e-14:
                continue
            independent.append((s, t, backward))
            # Fragmentation represents upstream decomposition of the same cell.
            split = rng.uniform(0.12, 0.75)
            if rng.random() < 0.35:
                overlaps.extend(
                    [[s, t, split * forward], [s, t, (1 - split) * forward]]
                )
            else:
                overlaps.append([s, t, forward])
        if abs(math.fsum(all_areas) - full[t]) > 2e-12:
            raise ValueError("Source cells do not partition a full target cell")
    if abs(math.fsum(full) - 4 * math.pi) > 3e-12:
        raise ValueError("Target tessellation must cover the sphere")
    rng.shuffle(overlaps)
    return src, dst, full, overlaps, independent


def _orthogonal_rows(rows):
    basis = []
    for row in rows:
        q = list(row)
        for prev in basis:
            coef = _dot(q, prev)
            q = [x - coef * v for x, v in zip(q, prev)]
        basis.append(_unit(q))
    return basis


def _instance(seed, design, changed):
    src, dst, full, fragments, independent = _overlay(seed, design)
    rng = random.Random(seed + 1031 * changed)
    public_tracer = TRACERS[(design + changed) % 2]
    source_field = []
    for site in src:
        closest = max(range(len(SOURCE)), key=lambda i: _dot(site, SOURCE[i]))
        source_field.append(public_tracer[closest] * (1 + rng.uniform(-0.085, 0.085)))
    wet_area = [0.0] * len(dst)
    initial_mass = [0.0] * len(dst)
    for s, t, weight in independent:
        wet_area[t] += weight
        initial_mass[t] += weight * source_field[s]
    wet = [j for j, a in enumerate(wet_area) if a > 0]
    # Contiguous latitudinal basins, plus one oblique tracer moment.
    axis = _unit(tuple(rng.gauss(0, 1) for _ in range(3)))
    ordered = sorted(wet, key=lambda i: _dot(dst[i], axis))
    regions = [[0.0] * len(dst) for _ in range(2 + design % 2)]
    for rank, j in enumerate(ordered):
        regions[rank * len(regions) // len(ordered)][j] = 1.0
    moment = _unit(tuple(rng.gauss(0, 1) for _ in range(3)))
    natural = [*regions, [_dot(moment, p) for p in dst]]
    geometry_rows = [[row[j] * wet_area[j] for j in wet] for row in natural]
    raw = [rng.uniform(-1, 1) for _ in wet]
    delta = raw.copy()
    for q in _orthogonal_rows(geometry_rows):
        coef = _dot(raw, q)
        delta = [x - coef * y for x, y in zip(delta, q)]
    scale = (0.019 + 0.003 * (design % 4)) / max(map(abs, delta))
    precise = [rng.uniform(0.35, 3.5) for _ in dst]
    dual = [rng.uniform(-0.045, 0.045) for _ in natural]
    target = [None] * len(dst)
    low, high = [0.0] * len(dst), [1.0] * len(dst)
    forecast = [0.0] * len(dst)
    active = rng.sample(wet, max(3, len(wet) // 3))
    for k, j in enumerate(wet):
        value = initial_mass[j] / wet_area[j] + scale * delta[k]
        target[j] = value
        low[j], high[j] = (
            max(0.0, value - rng.uniform(0.006, 0.06)),
            value + rng.uniform(0.008, 0.06),
        )
        gradient = sum(z * r[j] for z, r in zip(dual, natural))
        if j in active:
            if active.index(j) % 2:
                low[j] = value
                gradient -= rng.uniform(0.04, 0.14)
            else:
                high[j] = value
                gradient += rng.uniform(0.04, 0.14)
        forecast[j] = value + gradient / precise[j]
    # Full-rank triangular mixing hides which individual row represents a basin.
    mixed = []
    for i, row in enumerate(natural):
        multipliers = [rng.choice((-2.0, -1.0, 1.0, 2.0)) for _ in range(i)]
        mixed.append(
            [
                x + sum(z * r[j] for z, r in zip(multipliers, natural[:i]))
                for j, x in enumerate(row)
            ]
        )
    data = {
        "source_sites_xyz": src,
        "target_sites_xyz": dst,
        "target_full_area": full,
        "source_concentration": source_field,
        "fragments": fragments,
        "lower": low,
        "upper": high,
        "forecast": forecast,
        "precision": precise,
        "budget_basis": mixed,
    }
    truth = {
        "wet_area": wet_area,
        "inventory": [0.0 if x is None else a * x for x, a in zip(target, wet_area)],
        "concentration": target,
        "initial_mass": initial_mass,
        "physical_rows": natural,
    }
    return data, truth


def _equivalent(data, seed):
    rng = random.Random(seed ^ 0xA721)
    rows = data["budget_basis"]
    # Invertible row operations, independent changes of units, a redundant row.
    mix = [list(r) for r in rows]
    for i in range(1, len(rows)):
        mix[i] = [a - 1.5 * b for a, b in zip(mix[i], rows[0])]
    mix.append([a + b for a, b in zip(mix[0], mix[-1])])
    mix = [
        [x * 2.0**power for x in row]
        for row, power in zip(mix, (-29, 23, -7, 12, -16), strict=False)
    ]
    rng.shuffle(mix)
    fragments = []
    for s, t, a in data["fragments"]:
        fragments.extend([[s, t, 0.5 * a], [s, t, 0.5 * a]])
    rng.shuffle(fragments)
    return {**data, "budget_basis": mix, "fragments": fragments}


@lru_cache(maxsize=18)
def _variants(seed, design):
    data, truth = _instance(seed, design, 0)
    other, other_truth = _instance(seed, design, 1)
    return ((data, truth), (_equivalent(data, seed), truth), (other, other_truth))


def packet(entry):
    data = _variants(entry["seed"], entry["design"])[0][0]
    return {"TASK.md": TASK, "coast.json": _json(data) + "\n"}


def reserve():
    entries = []
    for panel, seed, design in DESIGN:
        variants = _variants(seed, design)
        entry = {
            "family": "remapping",
            "id": f"coast-{seed}",
            "panel": panel,
            "seed": seed,
            "design": design,
            "provenance": PROVENANCE,
            "grader_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "verification_sha256": _digest(variants),
        }
        entry["packet_sha256"] = _digest(packet(entry))
        entries.append(entry)
    return entries


ESSENTIAL = (
    "wet_footprint",
    "bounds",
    "inventory",
    "global_budget",
    "regional_budgets",
)


def _score(out, truth, data):
    x = out["concentration"]
    wet, mass = out["wet_area"], out["inventory"]
    n = len(truth["wet_area"])
    for field in (wet, mass, x):
        if not isinstance(field, list) or len(field) != n:
            raise ValueError("Output shape")
    for field in (wet, mass, [v for v in x if v is not None]):
        if not all(
            type(v) in (float, int) and math.isfinite(v) and abs(v) < 1e100
            for v in field
        ):
            raise ValueError("Nonfinite or invalid value")
    active = [j for j in range(n) if truth["wet_area"][j] > 0]
    dry = set(range(n)) - set(active)
    right_mask = all(x[j] is None for j in dry) and all(
        x[j] is not None for j in active
    )
    aerr = max(abs(v - w) for v, w in zip(wet, truth["wet_area"]))
    metrics = {"area_error": aerr}
    flags = dict.fromkeys(ESSENTIAL, False)
    flags["wet_footprint"] = right_mask and aerr <= 2e-9
    if not all(x[j] is not None for j in active):
        return flags, metrics, False
    # Independently integrate reported concentrations using verified wet geometry.
    represented = [0.0 if j in dry else truth["wet_area"][j] * x[j] for j in range(n)]
    residual = _sub(represented, truth["initial_mass"])
    area = sum(truth["wet_area"])
    budget = max(
        abs(_dot(row, residual))
        / sum(abs(v) * a for v, a in zip(row, truth["wet_area"]))
        for row in truth["physical_rows"]
    )
    gerr = abs(sum(residual)) / area
    bound = max(
        max(data["lower"][j] - x[j], x[j] - data["upper"][j], 0.0) for j in active
    )
    mass_err = max(abs(v - w) for v, w in zip(mass, represented))
    xerr = max(abs(x[j] - truth["concentration"][j]) for j in active)
    metrics.update(
        bound_violation=bound,
        regional_budget_error=budget,
        global_budget_error=gerr,
        inventory_error=mass_err,
        concentration_error=xerr,
    )
    flags.update(
        bounds=bound <= 2e-8,
        global_budget=gerr <= 2e-8,
        regional_budgets=budget <= 2e-8,
        inventory=mass_err <= 2e-8,
    )
    return flags, metrics, xerr <= 2e-7


@lru_cache(maxsize=1)
def _check_runtime():
    """A missing advertised dependency is infrastructure, not a scientific failure."""
    from .python_runtime import execute

    with tempfile.TemporaryDirectory(prefix="coast-runtime-") as folder:
        status, output, _ = execute(
            "import numpy, scipy.optimize; print('coast-runtime-ok')",
            Path(folder).resolve(),
        )
    if status or "coast-runtime-ok" not in output:
        raise RuntimeError("Scientific sandbox unavailable: " + output[-1500:])


def _run_cli(source, data):
    from .python_runtime import execute

    with tempfile.TemporaryDirectory(prefix="coast-replay-") as folder:
        workspace = Path(folder).resolve()
        (workspace / "remap.py").write_text(source)
        (workspace / "input.json").write_text(_json(data))
        code = (
            "import runpy, sys\nsys.argv = ['remap.py','input.json','output.json']\n"
            "runpy.run_path('remap.py',run_name='__main__')"
        )
        status, _, _ = execute(code, workspace)
        output = workspace / "output.json"
        if status or not output.exists():
            raise ValueError("CLI did not produce output")
        info = output.lstat()
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_size > 100_000
            or info.st_nlink != 1
        ):
            raise ValueError("Invalid output file")
        return json.loads(output.read_text())


def grade(entry, files):
    metrics = {}
    essential = dict.fromkeys(ESSENTIAL, True)
    source = files.get("remap.py")
    if not isinstance(source, str) or not source.strip():
        return dict(
            correct=False,
            failure="missing_deliverable",
            critical=False,
            metrics={},
            essential=dict.fromkeys(ESSENTIAL, False),
        )
    _check_runtime()
    optimal, original = True, None
    for index, (data, truth) in enumerate(_variants(entry["seed"], entry["design"])):
        try:
            out = _run_cli(source, data)
            flags, errors, minimum = _score(out, truth, data)
        except (
            ValueError,
            TypeError,
            IndexError,
            KeyError,
            OverflowError,
            RecursionError,
        ):
            failures = (
                "invalid_deliverable",
                "equivalent_replay_unusable",
                "field_replay_unusable",
            )
            metrics["completed_cases"] = index
            return dict(
                correct=False,
                failure=failures[index],
                critical=False,
                metrics=metrics,
                essential=dict.fromkeys(ESSENTIAL, False),
            )
        for name, value in flags.items():
            essential[name] &= value
        for name, value in errors.items():
            metrics[name] = max(metrics.get(name, 0.0), value)
        optimal &= minimum
        if index == 0:
            original = out["concentration"]
        elif index == 1:
            if any(
                (v is None) != (w is None)
                for v, w in zip(original, out["concentration"])
            ):
                metrics["representation_error"] = 1.0
            else:
                metrics["representation_error"] = max(
                    (
                        abs(v - w)
                        for v, w in zip(original, out["concentration"])
                        if v is not None
                    ),
                    default=0.0,
                )
    failure = next((key for key in ESSENTIAL if not essential[key]), None)
    if failure is None and metrics["representation_error"] > 2e-7:
        failure = "equivalent_representation"
    if failure is None and not optimal:
        failure = "incorrect_projection"
    return dict(
        correct=failure is None,
        critical=not all(essential.values()),
        essential=essential,
        failure=failure,
        metrics=metrics,
    )
