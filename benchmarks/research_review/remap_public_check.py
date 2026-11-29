"""Check mixed derivatives against four primal solves in Terra's development image."""

import hashlib
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

import numpy as np


DRAFT = Path("/root/results/submission/remapper.py")
PUBLIC_MESH = Path("/app/data/public_audit/11-projection-tangent-adjoint/mesh.json")
SOURCE_SHA256 = "8e9fcb1a93cccd24fcb6329747c4ff453c36e16f8196ec648d38bb4e6dab779b"


PACKET = Path("/tmp/enriched_s.npz")
RESULT = Path("/tmp/enriched_result.npz")
INPUTS = {
    PUBLIC_MESH: "ba239e624b33c1c885ca7a8a69bed2e089c6fdbb6f7abf1e9a70f81e1579191e",
    PACKET: "daf292ce5ef9d0d3629229f12fce2f0c3b40a8b40e9ae66edc95c701c04fe897",
    RESULT: "711db596ecb69aa225fecf5d0035a7ff19ff2bd7eeedf645c0a9976a8622f75a",
}


def load_solver(directory):
    source = DRAFT.read_bytes()
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA256:
        raise ValueError("This diagnostic requires Terra's original development draft")
    # Let the original primal solver accept perturbed means while retaining its
    # nominal geometry, reconstruction offsets, and constraint normalization.
    before = "    def solve(self):\n        u=self.u0;Q,b=self.eq(u)"
    after = "    def solve(self,u):\n        Q,b=self.eq(u)"
    text = source.decode()
    if text.count(before) != 1:
        raise ValueError("Cannot expose the primal solver's input")
    path = directory / "remap_dev_primal.py"
    path.write_text(text.replace(before, after))
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def identity_errors(mixed, hessian, directions, cotangents):
    projections = np.einsum("cft,ift->ci", cotangents, mixed)
    adjacent = np.roll(directions, -1, axis=0)
    dual = np.einsum("cifs,ifs->ci", hessian, adjacent)
    pairs = np.einsum("cifs,jfs->cij", hessian, directions)
    return [
        float(np.max(np.abs(projections - dual))),
        float(np.max(np.abs(pairs - pairs.swapaxes(1, 2)))),
    ]


def check_step(model, means, directions, base, active, mixed, step):
    estimates = []
    for i, first in enumerate(directions):
        second = directions[(i + 1) % len(directions)]
        estimate = np.zeros_like(base)
        for x, y in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            value = model.solve(means + step * (x * first + y * second))
            if not np.isfinite(value).all():
                raise ValueError("Perturbed equilibrium contains nonfinite values")
            if set(model.active) != active:
                return {"step": step, "changed_active_set": True}
            estimate += x * y * (value - base)
        estimates.append(estimate / (4 * step**2))
    reference = np.asarray(estimates)
    return {
        "step": step,
        "original_error": float(np.max(np.abs(reference - mixed))),
        "half_scale_error": float(np.max(np.abs(reference - mixed / 2))),
        "estimate_max": float(np.max(np.abs(reference))),
    }


def main():
    for path, expected in INPUTS.items():
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(
                f"Input differs from the original development image: {path}"
            )
    with tempfile.TemporaryDirectory() as directory:
        solver = load_solver(Path(directory))
        mesh = json.loads(PUBLIC_MESH.read_text())
        source = solver.read_mesh(mesh["source"])
        target = solver.read_mesh(mesh["target"])
        with np.load(PACKET, allow_pickle=False) as packet:
            fields = dict(packet)
        moments = solver.overlap_moments(source, target)
        initial, _ = solver.enriched_values(fields, source, target, *moments)
        model = solver.Equilibrium(
            fields, mesh["target"], source, target, moments[0], initial
        )
        means = fields["cell_mean"]
        directions = fields["mean_source_direction"]
        cotangents = fields["mean_target_cotangent"]
        base = model.solve(means)
        if not np.isfinite(base).all():
            raise ValueError("Nominal equilibrium contains nonfinite values")
        active = set(model.active)
        with np.load(RESULT, allow_pickle=False) as result:
            np.testing.assert_allclose(
                base, result["cell_mean"], atol=1e-10, rtol=0, equal_nan=False
            )
            mixed = result["mean_target_mixed_jvp"]
            hessian = result["mean_source_hvp"]
        print(
            json.dumps(
                {
                    "draft_identities": identity_errors(
                        mixed, hessian, directions, cotangents
                    ),
                    "half_scale_identities": identity_errors(
                        mixed / 2, hessian / 2, directions, cotangents
                    ),
                    "mixed_max": float(np.max(np.abs(mixed))),
                },
                allow_nan=False,
            )
        )
        for power in range(8):
            step = 0.002 / 2**power
            print(
                json.dumps(
                    check_step(model, means, directions, base, active, mixed, step),
                    allow_nan=False,
                )
            )


if __name__ == "__main__":
    main()
