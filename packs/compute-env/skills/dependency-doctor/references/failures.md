# Common dependency failures in scientific Python

| Symptom | Usual cause | Fix |
| --- | --- | --- |
| `A module that was compiled using NumPy 1.x cannot be run in NumPy 2.x` | A compiled package (often an older pandas, SciPy, scikit-learn, h5py or a lab's own C extension) predates NumPy 2 | Upgrade that package; if impossible, pin `numpy<2` and note it |
| `AttributeError: module 'numpy' has no attribute 'float'` (or `int`, `bool`, `object`) | Aliases removed in NumPy 1.24 | Use `float`, `int`, `bool`, `object`, or `np.float64` |
| `AttributeError: ... has no attribute 'NaN'` / `'Inf'` / `'product'` | Names removed in NumPy 2.0 | `np.nan`, `np.inf`, `np.prod` (see `deps_check.py` for the full list) |
| `AttributeError: 'DataFrame' object has no attribute 'append'` | Removed in pandas 2.0 | `pd.concat([df, new_rows])` |
| `AttributeError: ... 'iteritems'` | Removed in pandas 2.0 | `.items()` |
| `ImportError: cannot import name 'simps' from 'scipy.integrate'` | Removed in SciPy 1.14 | `scipy.integrate.simpson` |
| `ModuleNotFoundError` in one terminal but not another | Two Pythons or two environments | Compare `sys.executable`; activate the right environment; use `python -m pip` so pip matches the interpreter |
| `ModuleNotFoundError: No module named 'sklearn'` after `pip install sklearn` | Wrong package name | Install `scikit-learn` (import names and package names differ: `cv2`/`opencv-python`, `PIL`/`pillow`, `yaml`/`pyyaml`, `Bio`/`biopython`) |
| `CUDA driver version is insufficient`, `no kernel image is available` | GPU driver, CUDA toolkit and framework builds do not match | Check `nvidia-smi` and the framework's compatibility table; install the build for the installed driver |
| Results change after reinstalling "the same" environment | Unpinned dependencies moved, or random number generators changed | Lock versions; compare outputs with golden files |
| Conda solve takes forever, or upgrades break pip-installed packages | pip packages installed on top of conda | Recreate the environment: conda packages first, pip last, then lock both |
| `GLIBC_2.xx not found` on a cluster | Binary wheel built for a newer Linux than the cluster's | Use the cluster's modules, a conda environment, or a container |

## Checking which interpreter is running

```bash
python -c "import sys; print(sys.executable, sys.version)"
python -m pip --version        # pip that belongs to this python
which -a python python3
```

## Pinning versus fixing

Pin when you must reproduce published results exactly, and record why.
Fix the code when the project will keep being developed. An environment
pinned to old releases forever stops receiving bug and security fixes and
gets harder to install every year.
