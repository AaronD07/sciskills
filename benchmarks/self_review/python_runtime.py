"""Scientific Python tool for the self-discovery study's isolated macOS workspaces."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
DEPENDENCIES = ROOT / "benchmark-runs/self-review/deps"
sys.path.insert(0, str(ROOT / "benchmarks/ledger-replay"))
import python_tool  # noqa: E402


def execute(code, workspace):
    work = Path(workspace).resolve()
    profile = python_tool.profile(work)
    profile += f"(allow file-read-data (subpath {json.dumps(str(DEPENDENCIES))}))"
    script = (
        "import resource;resource.setrlimit(resource.RLIMIT_CPU,(120,125));"
        "resource.setrlimit(resource.RLIMIT_FSIZE,(8388608,8388608));"
        f"import sys,os;sys.path[:0]=[os.getcwd(),{str(DEPENDENCIES)!r}];"
        "exec(compile(sys.stdin.read(),'<task>','exec'),{'__name__':'__main__'})"
    )
    env = {
        "HOME": str(work),
        "TMPDIR": str(work),
        "PATH": "/usr/bin:/bin",
        "LC_ALL": "C",
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
    }
    with tempfile.TemporaryFile() as output:
        try:
            proc = subprocess.run(
                [
                    "/usr/bin/sandbox-exec",
                    "-p",
                    profile,
                    python_tool.interpreter(),
                    "-I",
                    "-B",
                    "-c",
                    script,
                ],
                cwd=work,
                env=env,
                input=code.encode(),
                stdout=output,
                stderr=subprocess.STDOUT,
                timeout=135,
            )
            status = proc.returncode
        except subprocess.TimeoutExpired:
            status = 124
        output.seek(0)
        return status, output.read(32_000).decode(errors="replace"), []


if __name__ == "__main__":
    python_tool.execute = execute
    python_tool.serve(
        Path(sys.argv[1]).resolve(),
        Path(sys.argv[2]),
        description="Run Python in the writable task directory. Files persist between calls. Read TASK.md for the requested output. NumPy and SciPy are installed. Shell and network are unavailable.",
    )
