"""Smoke-test discovery of the Lean pack through the local Claude Code subscription."""

import json
import os
from pathlib import Path
import subprocess
import tempfile

from benchmarks.lean_proofs import trial
from benchmarks.research_review import client
from .trial import OUT, save


def control(case, arm, out):
    auth = client.authenticate()
    with tempfile.TemporaryDirectory(prefix="proof-control-") as tmp:
        work = Path(tmp) / "project"
        trial.prepare(case, arm, work)
        binary = Path.home() / ".local/bin/claude"
        env = {
            k: os.environ[k]
            for k in ("HOME", "USER", "LANG", "PATH", "TMPDIR")
            if k in os.environ
        }
        cmd = [
            str(binary),
            "-p",
            trial.PROMPTS["plain"] + " The proof files are in your current directory.",
            "--model",
            client.MODELS["haiku"],
            "--output-format",
            "stream-json",
            "--verbose",
            "--no-session-persistence",
            "--setting-sources",
            "project",
            "--strict-mcp-config",
            "--mcp-config",
            '{"mcpServers":{}}',
            "--tools",
            "Read,Grep,Glob,Write,Edit,Skill,Bash",
            "--allowedTools",
            *trial.ALLOWED,
        ]
        # Keep the adjacent benchmark repository and its reference answers outside the trial.
        if Path("/usr/bin/sandbox-exec").exists():
            paths = {
                trial.REPO,
                *map(
                    Path, os.environ.get("SCISKILLS_HIDE_PATHS", "").split(os.pathsep)
                ),
            } - {Path(".")}
            denies = " ".join(
                "(subpath " + json.dumps(str(p.resolve())) + ")" for p in paths
            )
            cmd = [
                "/usr/bin/sandbox-exec",
                "-p",
                "(version 1)(allow default)(deny file-read* file-write* "
                + denies
                + ")",
                *cmd,
            ]
        done = subprocess.run(
            cmd,
            cwd=work,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=480,
        )
        out.mkdir(parents=True, exist_ok=True)
        stem = out / (case + "-" + arm)
        stem.with_suffix(".jsonl").write_text(done.stdout)
        events = [
            json.loads(line)
            for line in done.stdout.splitlines()
            if line.startswith("{")
        ]
        result = next(
            (event for event in reversed(events) if event.get("type") == "result"), {}
        )
        observed = list(result.get("modelUsage", {}))
        if (
            done.returncode
            or result.get("is_error", True)
            or observed != [client.MODELS["haiku"]]
        ):
            raise RuntimeError(f"Invalid subscription session for {case}/{arm}")
        save(
            stem.with_suffix(".json"),
            dict(
                case=case,
                arm=arm,
                message=result["result"],
                observed=observed,
                seconds=result["duration_ms"] / 1000,
                auth=auth,
            ),
        )


if __name__ == "__main__":
    for case, arm in (
        ("0-clean", "baseline"),
        ("4-hidden-hypothesis", "skill"),
        ("0-clean", "skill"),
        ("4-hidden-hypothesis", "baseline"),
    ):
        control(case, arm, OUT / "lean-control")
