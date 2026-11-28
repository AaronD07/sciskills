# Lean checkers: what each one checks and how to run it

Since Lean v4.35, the toolchain installed by `elan` ships every checker below,
in `~/.elan/toolchains/<toolchain>/bin`. Check the exact list for your toolchain
with `ls` there; older toolchains ship fewer.

| Tool | Checks | Command (run in the project) | Notes |
| --- | --- | --- | --- |
| `lake build` | Elaboration plus Lean's kernel on every declaration | `lake build` | `sorry` is a warning; axioms are allowed |
| `#print axioms` | Axioms a theorem depends on, transitively | `lake env lean File.lean` with `#print axioms thm` | Expected: `propext`, `Classical.choice`, `Quot.sound` |
| `leanchecker` | Replays every declaration in the compiled `.olean` files through the kernel | `lake env leanchecker Module` | Catches declarations added without checking. `--fresh` also replays imports (single module only) |
| `lake comparator` | Each named theorem has exactly the challenge's statement, uses only permitted axioms, and passes the kernel | `lake comparator` (reads `comparator.json`) | Needs `lake-manifest.json` and `bwrap` (Linux); `--paranoid` adds every kernel below |
| `lake check` | Every declaration in the project: kernel and standard axioms | `lake check` | Exports the whole environment, so it is slower than comparator; `--paranoid` adds every kernel below |
| `leanexport` | Writes declarations as NDJSON for external kernels | `lake env leanexport Module > out.ndjson` | The export format must match the toolchain that compiled the `.olean` files |
| `leanchecker-paranoid` | Lean's kernel with extra checks | via `--paranoid` or `--from-export` | Much slower than the default kernel |
| `lean4lean` | A kernel written in Lean | via `--paranoid` | Must match the core version; run directly on `.olean` files it can fail with "incompatible header", while through comparator's export it works |
| `nanoda_bin` | An independent kernel written in Rust | via `--paranoid`, or `nanoda_bin config.json` | Fast and parallel |
| `con-leche`, `con-ron` | Independently implemented checkers (Lean and Rust) with a machine-checked soundness theorem in `--verified` mode | via `--paranoid`, or `con-leche FILE.ndjson` | Some versions decline unusual inductive types; a decline is not a rejection |

`lean_audit.py` runs `lake build`, `#print axioms`, `leanchecker` and
`lake comparator` at the standard level. At the full level it adds
`--paranoid` to comparator and runs `lake check`. For the strongest result,
run `lake check --paranoid` yourself as well; it takes several times longer.

## Sandboxing

`lake comparator` and `lake check` treat the project as untrusted. They build
and export it inside a `bwrap` sandbox with no network and a read-only
filesystem, which matters because building runs the project's own code.
`bwrap` is Linux-only. On macOS the audit passes `--inadvisably-no-sandbox`
and says so in the report. That is fine for your own code; for anyone else's,
use a Linux VM or container.

## Resource expectations

Measured on the practice project in `examples/lean-trust-audit/` (Lean core
only, an 8-core laptop):

| Check | Time |
| --- | --- |
| Standard audit | about 7 seconds |
| `lake comparator --paranoid` | seconds (exports only what the target theorems use) |
| `lake check` | about 100 seconds (exports roughly 58,000 declarations from Lean core) |
| `lake check --paranoid` | several minutes |

Measured on the 2026 Riemann Hypothesis proof, as reported on Andrew
Sutherland's verification page (math.mit.edu/~drew/grh/). This is about 17.4 million
lines of source, and the export unpacks to 61.5 GB:

| Check | Reported result |
| --- | --- |
| `leanchecker` on all 175,187 modules | accepted |
| nanoda on the full export | accepted in 27 min 42 s on 80 threads |
| Lean default kernel from export | accepted in 48 h on one thread, peak 82.6 GiB (9 h with allocator tuning) |
| Paranoid kernel from export | accepted in 72 h, peak 98.8 GiB (10 h tuned) |
| con-leche `--verified` | accepted in about 3 minutes on 64 threads |
| lean4lean on the `.olean` files | accepted; five modules needed a raised step limit |
| `lake comparator` from exports | "Your solution is okay!" after about 123 h |
| Sandboxed rebuild on a separate machine | byte-identical export |

The compact edition of the same proof (github.com/lsernau/grh-lean,
`grh-compact/`, about 76,000 lines) builds in one to two hours on 12 cores with
24 GB of memory. Its README asks for 64 GB and a few hours for Comparator.

## Version pitfalls

- Toolchain mismatch: `lean-toolchain` must match the Mathlib commit in
  `lake-manifest.json`. A mismatched cache means rebuilding Mathlib from source.
- Exports are toolchain-specific; external kernels must read the format that
  `leanexport` from the same toolchain wrote.
- A checker that declines (exit 2, "unsupported") has not rejected anything.
  Report it as not run.
- Timeouts in external kernels (`deterministic timeout`) can need a raised
  step limit. Report that the limit was raised.

## How the Riemann Hypothesis proof was checked

This is a model for checking an extraordinary claim:

1. The statement was Mathlib's existing `RiemannHypothesis` definition, so nobody had to trust a new definition.
2. The challenge was a separate export of the statements with `sorry`, compared by Comparator and by `con-leche --compare`.
3. The axioms were checked: only the three standard ones.
4. Several independent kernels ran on the same export, written by different people in different languages.
5. An independent sandboxed rebuild on another machine reproduced the export byte for byte.
6. Hashes of everything were published so others can repeat the checks.
