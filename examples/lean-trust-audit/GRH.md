# Auditing the compact Riemann Hypothesis proof

The compact edition of the 2026 Riemann Hypothesis proof (github.com/lsernau/grh-lean,
folder `grh-compact/`, about 76,000 lines, Apache 2.0) uses the same
`comparator.json` format as the practice project, so `lean_audit.py` runs on
it unchanged.

## On any machine: quick audit (seconds, no build)

```bash
git clone --depth 1 https://github.com/lsernau/grh-lean.git
python3 -I packs/lean/skills/lean-trust-audit/scripts/lean_audit.py grh-lean/grh-compact --level quick
```

Result at commit `72fead1` (25 Nov 2026):

- **statements**: the challenge depends on `Challenge.lean` (20 lines) and `src/Statements.lean` (16 lines), plus Mathlib. Those 36 lines are what a person must read to trust the result. `riemannHypothesis` uses Mathlib's own `RiemannHypothesis`; the other four statements are defined in `Statements.lean`.
- **scan**: no `sorry`, `axiom`, `native_decide` or kernel switches in 796 files. It flags 373 `include` lines for review; those matter only if the comparator rejects a target statement.

## On a Linux machine with 24 GB or more: full audit

The README of `grh-compact` reports one to two hours on 12 cores with 24 GB of
memory for the build, and asks for 64 GB and a few hours for Comparator. A
laptop with 8 GB cannot build it. A cloud VM with 16 vCPUs and 64 GB, or a
university cluster node, is enough.

```bash
# Lean, through elan
curl -sSf https://raw.githubusercontent.com/leanprover/elan/master/elan-init.sh | sh -s -- -y
source ~/.elan/env
sudo apt-get install -y bubblewrap      # lets Lean sandbox the build

cd grh-lean/grh-compact
lake exe cache get                      # prebuilt Mathlib; skipping this adds about 85 minutes
python3 /path/to/lean_audit.py . --level quick
python3 /path/to/lean_audit.py . --lock # only after reading the 36 lines yourself
python3 /path/to/lean_audit.py . --level full --json grh-report.json
```

`lean_audit.py` runs `lake build`, which builds the whole proof. It then runs
`#print axioms`, `leanchecker` and `lake comparator --paranoid` (Lean's default
and paranoid kernels, lean4lean, nanoda, con-leche and con-ron), then `lake check`.

## Planting bugs in the real proof

Each kind of bug in `variants/` can be planted in `grh-compact/src/Main.lean`, the
file that states the five theorems. Only that file and the modules that import it
rebuild, so each variant costs minutes once the proof is built:

- **Hidden hypothesis**: add `variable (h : ...)` and `include h` above the five
  theorems. The proofs stay as they are. Expected: comparator rejects, and the
  mismatch report shows the extra hypothesis.
- **Shadowed definition**: wrap the theorems in a namespace that defines its own
  `RiemannHypothesis`, and prove them with `_root_.` names. Expected: comparator rejects.
- **Kernel bypass**: add a declaration of type `DirichletLNonvanishingRightOfHalf`
  through `addDecl` with `debug.skipKernelTC`, and use it in place of `New.grh`.
  Expected: build and axioms pass; leanchecker and comparator reject.
- **Edited statements file**: weaken a definition in `src/Statements.lean` and adjust
  the proof to match. Expected: every machine check passes; only the statement lock fails.

A cheaper variant needs no proof build at all. Replace `src/Main.lean` with a
short file that imports only `Statements` and "proves" the five theorems from one
unchecked declaration, then run `lake build Main` and `lake comparator`. That needs
only the Mathlib cache, so it may fit on a laptop with 8 GB; this has not been tested.
