"""A Python for trial sessions whose scientific packages import even in isolated mode.

On this Mac numpy, scipy and pandas live in the user site, which `python3 -I` ignores. Sonnet runs Python
with -I by habit, so without this it could not import them and delivered no answer on some tasks. The
environment below is a venv (outside the repository, which sessions cannot read) that sees the same
installed packages through a .pth file. Nothing is downloaded.

    python3 -m benchmarks.traps.pyenv
"""

from pathlib import Path
import site
import subprocess
import sys

HOME = Path.home() / "Library" / "Caches" / "sciskills-traps" / "pyenv"
BIN = HOME / "bin"
PACKAGES = ("numpy", "scipy", "pandas", "sklearn")


def ensure() -> Path:
    """Create the environment if needed and confirm the packages import with -I. Returns its bin folder."""
    if not (BIN / "python3").exists():
        HOME.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([sys.executable, "-m", "venv", "--system-site-packages", str(HOME)], check=True)
    for packages in HOME.glob("lib/python*/site-packages"):
        (packages / "host_user_site.pth").write_text(site.getusersitepackages() + "\n", encoding="utf-8")
    check = subprocess.run([str(BIN / "python3"), "-I", "-c", "import " + ", ".join(PACKAGES)],
                           capture_output=True, text=True)
    if check.returncode:
        raise RuntimeError("trial Python cannot import the scientific packages: " + check.stderr[-300:])
    return BIN


if __name__ == "__main__":
    sys.stdout.write(f"trial Python ready at {ensure()}\n")
