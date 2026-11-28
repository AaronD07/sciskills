---
name: dependency-doctor
description: Diagnose and fix Python dependency problems in scientific projects, including missing or undeclared packages, unpinned versions, conda and pip mixed in one environment, NumPy 2 and pandas 2 breakage, binary incompatibilities and CUDA mismatches. Use when code that used to run now fails after an install or upgrade, when an import error or "module compiled against a different NumPy" error appears, when setting up someone else's project, or before upgrading major dependencies.
---

# Dependency doctor

Use when an environment is broken, or before changing one. Most "it worked last month" failures in scientific Python come from a few causes: a package that was never declared, an unpinned dependency that moved to a new major version, an API removed in NumPy 2 or pandas 2, or compiled packages built against a different NumPy or CUDA.

## Workflow

1. **Read the error and the environment first.** Note the exact error message and which import or call fails. Then record:
   - `python --version`
   - `python -m pip list` (or `conda list`)
   - which interpreter is running (`python -c "import sys; print(sys.executable)"`). A surprising number of failures are a different Python than expected.
2. **Check the project statically.** Run `python3 scripts/deps_check.py PROJECT` from this skill's folder. It reports:
   - imported third-party packages that no dependency file declares
   - declared packages with no version constraint
   - a missing lockfile
   - conda environments with pip packages on top
   - calls to APIs removed in NumPy 1.24/2.0, pandas 2.0 and recent SciPy, each with its replacement

   Nothing is installed or imported.
3. **Match the failure to a known cause.** See [the failure guide](references/failures.md):
   - "compiled using NumPy 1.x cannot be run in NumPy 2" means a binary package is older than NumPy 2. Upgrade it or pin `numpy<2` temporarily.
   - `AttributeError: module 'numpy' has no attribute 'float'` means removed API; apply the scan's replacement.
   - CUDA errors mean the driver, toolkit and framework versions don't match.
   - An import working in one terminal and not another means two environments.
4. **Fix in the smallest safe step.**
   - Prefer fixing the code over pinning old versions, unless the user needs the old results reproduced exactly.
   - Declare every directly imported package in the project's dependency file.
   - Make one change at a time and rerun the failing command after each.
   - Never install into the system or base environment; create a fresh virtual environment or conda environment.
5. **Lock the working state.** Once it runs, record exact versions with the project's tool (`uv lock`, `poetry lock`, `conda-lock`, or `pip freeze > requirements-lock.txt` with its platform caveat). See `pin-the-environment`.
6. **Check results, not just imports.** After a major-version change (NumPy, pandas, SciPy, scikit-learn), rerun the tests and compare key outputs with the old environment (`golden-file-regression`). Defaults change between major versions, for example random number generators, algorithm defaults and dtype promotion rules.
7. **Report** the cause, the changes made (code and versions), the lockfile written, and whether results were compared.

## Guardrails

- Ask before upgrading or downgrading anything in an environment the user relies on, and before deleting environments.
- Never run `pip install` into a conda base environment or the system Python.
- Do not "fix" a removed-API error by pinning an old library forever without telling the user; that is technical debt with a security cost.
- Do not mix conda and pip for the same package. If pip is needed inside conda, install conda packages first, then pip, and lock both.

## Completion checklist

- [ ] Error, interpreter and installed versions recorded
- [ ] `deps_check.py` run; findings fixed or explained
- [ ] Root cause identified, not just the symptom silenced
- [ ] Fix applied in a fresh or isolated environment
- [ ] Working versions locked
- [ ] Tests and key outputs compared after any major-version change
