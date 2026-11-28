# Setting up Lean 4 and Mathlib

## Install

- **elan** manages Lean versions, the way `rustup` or `pyenv` manage theirs. On macOS: `brew install elan-init`. On Linux, use the installer from github.com/leanprover/elan.
- Do not install Lean itself directly. Each project's `lean-toolchain` file names its version, and elan downloads that version the first time you run `lake` in the project.
- A toolchain takes about 3 GB on disk (v4.35.0 on macOS, including the bundled external checkers).

## Start a Mathlib project

```bash
lake new my_project math        # creates a project that depends on Mathlib
cd my_project
lake exe cache get              # download prebuilt Mathlib instead of compiling it
lake build
```

`lake exe cache get` matters. Without it, Lake compiles Mathlib from source, which
takes hours. Run it again whenever `lake-manifest.json` changes.

## Versions

- `lean-toolchain` pins Lean, for example `leanprover/lean4:v4.35.0`.
- `lake-manifest.json` pins every dependency to a commit. Commit both files.
- Mathlib supports one Lean version per commit. To change either, update Mathlib with `lake update mathlib` and copy Mathlib's own `lean-toolchain` into the project, then run `cache get` again.
- Changing versions in the middle of a proof usually breaks some proofs. Do it deliberately, on a branch.

## Resources

| Project | Disk | Memory | Build time |
| --- | --- | --- | --- |
| Lean core only (the practice project) | about 3 GB toolchain | under 1 GB | seconds |
| Small Mathlib project, cache downloaded | about 3 GB toolchain plus several GB of Mathlib | 4 to 8 GB | minutes |
| Compact 2026 RH proof (76,000 lines) | tens of GB | 24 GB | 1 to 2 hours on 12 cores |

Lean uses one process per file being compiled, so memory grows with the number
of parallel jobs. If a build is killed for lack of memory, limit the jobs with
`LEAN_NUM_THREADS` or build one module at a time.

## Common failures

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| Build starts compiling hundreds of Mathlib files | Cache not downloaded, or versions mismatched | `lake exe cache get`; check `lean-toolchain` against Mathlib's |
| `unknown package` or `unknown module` | Import path wrong, or lakefile library missing | Check the module name matches the file path under the library's `srcDir` |
| `(deterministic) timeout` / `maxHeartbeats` | A tactic search too large | Use `simp only [...]`, give more explicit terms, or raise the limit for that declaration only |
| `incompatible header` reading `.olean` | Tool built for a different Lean version | Use the tool bundled with the project's toolchain (`lake env TOOL`) |
| `no default toolchain configured` | Running a Lean tool outside a project | `cd` into the project, or use `lake env` |
