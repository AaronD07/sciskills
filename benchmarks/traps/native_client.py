"""Native subscription sessions for Claude Code and Codex, with project-installed skills discoverable.

The older subscription client (research_review/client.py) disables the Skill tool and the shell, so it
cannot test skills installed from the start. This module launches the ordinary CLIs in a trial workspace:
no user-level skills, plugins, hooks or rules; the benchmark repository unreadable; subscription billing.
"""

from collections.abc import Mapping, Sequence
import glob
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import threading
import time

from benchmarks.research_review import client

from . import pyenv

REPO = Path(__file__).resolve().parents[2]
MODEL_IDS = {name: client.MODELS[name] for name in ("haiku", "sonnet", "terra")}
PROVIDERS = {"haiku": "claude", "sonnet": "claude", "terra": "codex"}
EFFORT = client.EFFORT
ENV_KEYS = ("HOME", "USER", "LANG", "PATH", "TMPDIR")
CLAUDE_TOOLS = "Read,Grep,Glob,Write,Edit,Skill,Bash"
CLAUDE_ALLOWED = ("Read", "Grep", "Glob", "Write", "Edit", "Skill") + tuple(
    f"Bash({tool}:*)" for tool in ("python3", "python", "cat", "ls", "grep", "head", "tail", "wc", "cd", "echo",
                                   "sed", "sort", "uniq", "awk", "cut", "find", "diff", "mkdir", "pwd"))
CODEX_OFF = ("plugins", "apps", "memories", "hooks")
SKILL_FILE = re.compile(r"skills/([a-z0-9][a-z0-9-]*)/SKILL\.md")
SKILL_SCRIPT = re.compile(r"skills/([a-z0-9][a-z0-9-]*)/(?!SKILL\.md)[\w./-]+")
RETRYABLE = ("cli_error", "stalled", "network_error")
NETWORK_MARKS = ("enotfound", "can't reach the api server", "waiting for network", "connection failed",
                 "econnreset", "connection dropped", "etimedout", "network is unreachable", "econnrefused",
                 "stream disconnected", "error sending request", "unable to connect", "request timed out",
                 "reconnecting...")


def clean_environment(source: Mapping[str, str]) -> dict[str, str]:
    """Only these variables reach a session; API keys in the caller's shell never do."""
    return {key: source[key] for key in ENV_KEYS if key in source}


def session_environment() -> dict[str, str]:
    """The allowlisted environment with the trial Python first, so python3 -I still finds numpy."""
    env = clean_environment(os.environ)
    if (pyenv.BIN / "python3").exists():
        env["PATH"] = f"{pyenv.BIN}{os.pathsep}{env.get('PATH', '')}"
    return env


def user_skill_files(home: Path) -> tuple[str, ...]:
    """Every user-level Codex skill, so a session can switch them off and see only project skills."""
    found = [path for root in (".agents/skills", ".codex/skills")
             for path in glob.glob(str(home / root / "**" / "SKILL.md"), recursive=True)]
    return tuple(sorted(set(found)))


def claude_command(model_id: str, prompt: str, hide: Sequence[Path]) -> list[str]:
    binary = shutil.which("claude") or str(Path.home() / ".local/bin/claude")
    denies = " ".join("(subpath " + json.dumps(str(path)) + ")" for path in hide)
    profile = "(version 1)(allow default)(deny file-read* file-write* " + denies + ")"
    return ["/usr/bin/sandbox-exec", "-p", profile, binary, "-p", prompt, "--model", model_id,
            "--effort", EFFORT, "--output-format", "stream-json", "--verbose", "--no-session-persistence",
            "--setting-sources", "project", "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
            "--permission-mode", "acceptEdits", "--tools", CLAUDE_TOOLS, "--allowedTools", *CLAUDE_ALLOWED]


def codex_command(model_id: str, hide: Sequence[Path], user_skills: Sequence[str]) -> list[str]:
    """Codex applies its own seatbelt, which cannot nest; a permission profile hides the paths instead."""
    rules = [('":root"', '"read"'), ('":project_roots"', '{"."="write"}')]
    rules += [(json.dumps(str(path)), '"none"') for path in hide]
    filesystem = "{" + ",".join(f"{key}={value}" for key, value in rules) + "}"
    disabled = "[" + ",".join("{path=" + json.dumps(path) + ",enabled=false}" for path in user_skills) + "]"
    switches = [arg for feature in CODEX_OFF for arg in ("--disable", feature)]
    return ["codex", "exec", "--ignore-user-config", "--ephemeral", "--skip-git-repo-check",
            "-c", 'default_permissions="trial"', "-c", "permissions.trial.filesystem=" + filesystem,
            "-c", "skills.config=" + disabled, *switches, "-m", model_id, "--json",
            "-c", 'web_search="disabled"', "-c", f'model_reasoning_effort="{EFFORT}"', "-"]


def _events(stdout: str) -> list[dict]:
    rows = []
    for line in stdout.splitlines():
        if line.startswith("{"):
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
    return rows


def _skills(texts: Sequence[str]) -> tuple[list[str], list[str]]:
    loaded = sorted({name for text in texts for name in SKILL_FILE.findall(text)})
    scripts = sorted({name for text in texts for name in SKILL_SCRIPT.findall(text)})
    return loaded, scripts


def parse_claude(stdout: str) -> dict:
    events = _events(stdout)
    init = next((e for e in events if e.get("type") == "system" and e.get("subtype") == "init"), {})
    result = next((e for e in reversed(events) if e.get("type") == "result"), {})
    uses = [block for e in events if e.get("type") == "assistant"
            for block in e.get("message", {}).get("content", [])
            if isinstance(block, dict) and block.get("type") == "tool_use"]
    tools = [{"name": u["name"], "input": json.dumps(u.get("input", {}))[:2000]} for u in uses]
    named = {str(u["input"].get("skill") or u["input"].get("command") or "").lstrip("/")
             for u in uses if u["name"] == "Skill"} - {""}
    texts = [json.dumps(u.get("input", {})) for u in uses if u["name"] != "Skill"]
    loaded, scripts = _skills(texts)
    return {"reply": result.get("result") or "", "tools": tools,
            "skills_loaded": sorted(named | set(loaded)), "skill_scripts": scripts,
            "skills_available": len(init.get("skills") or []), "api_key_source": init.get("apiKeySource"),
            "served_models": sorted(result.get("modelUsage") or {}), "turns": result.get("num_turns"),
            "usage": result.get("usage") or {}, "finished": bool(result),
            "error": (result.get("result") or "error") if result.get("is_error") else ""}


def parse_codex(stdout: str) -> dict:
    events = _events(stdout)
    items = [e.get("item") or {} for e in events if e.get("type") == "item.completed"]
    messages = [i.get("text", "") for i in items if i.get("type") == "agent_message"]
    commands = [i for i in items if i.get("type") == "command_execution"]
    tools = [{"name": "shell", "input": str(c.get("command"))[:2000], "exit": c.get("exit_code")} for c in commands]
    failures = [json.dumps(e) for e in events if e.get("type") in ("error", "turn.failed")]
    failures += [json.dumps(i) for i in items if i.get("type") == "error"]
    done = next((e for e in reversed(events) if e.get("type") == "turn.completed"), {})
    loaded, scripts = _skills([str(c.get("command")) for c in commands])
    return {"reply": messages[-1] if messages else "", "tools": tools, "skills_loaded": loaded,
            "skill_scripts": scripts, "skills_available": None, "api_key_source": None,
            "served_models": sorted({e["model"] for e in events if e.get("model")}),
            "turns": None, "usage": done.get("usage") or {}, "finished": bool(done),
            "error": "\n".join(failures) if failures and not done else ""}


def classify(provider: str, model_id: str, parsed: Mapping, returncode: int | None, stderr: str,
             timed_out: bool) -> str:
    if timed_out:
        return "timeout"
    if parsed["error"] or not parsed["finished"] or returncode:
        return client._failure(parsed["error"] + "\n" + stderr)
    if provider == "claude":
        if parsed["api_key_source"] not in (None, "none"):
            return "not_subscription"
        if parsed["served_models"] != [model_id]:
            return "model_identity_mismatch"
    elif parsed["served_models"] and parsed["served_models"] != [model_id]:
        return "model_identity_mismatch"
    return "completed"


def network_failure(error: str, stderr: str, client_errors: str) -> bool:
    """True when a session ended, or hung until its limit, because the machine was offline."""
    text = "\n".join((error, stderr[-4000:], client_errors)).lower()
    return any(mark in text for mark in NETWORK_MARKS)


def error_events(stdout: str, last: int = 12) -> str:
    """Error messages the client itself emitted near the end; never the agent's own tool output."""
    found = []
    for event in _events(stdout)[-last:]:
        item = event.get("item") or {}
        if event.get("type") in ("error", "turn.failed") or item.get("type") == "error":
            found.append(json.dumps(event))
        if event.get("type") == "result" and event.get("is_error"):
            found.append(str(event.get("result")))
    return "\n".join(found)


def _drain(stream, sink: list[str], beat: list[float]) -> None:
    for line in iter(stream.readline, ""):
        sink.append(line)
        beat[0] = time.monotonic()
    stream.close()


def _run(command: Sequence[str], cwd: Path, stdin: str | None, timeout: float,
         idle_limit: float) -> tuple[str, str, int | None, str]:
    """Return stdout, stderr, the return code and how it ended: exited, timeout or stalled (no output)."""
    process = subprocess.Popen(command, cwd=cwd, env=session_environment(), text=True,
                               stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    out: list[str] = []
    err: list[str] = []
    beat = [time.monotonic()]
    readers = [threading.Thread(target=_drain, args=(process.stdout, out, beat), daemon=True),
               threading.Thread(target=_drain, args=(process.stderr, err, beat), daemon=True)]
    for reader in readers:
        reader.start()
    if stdin is not None:
        process.stdin.write(stdin)
        process.stdin.close()
    started, ended = time.monotonic(), "exited"
    while process.poll() is None:
        now = time.monotonic()
        if now - started > timeout or now - beat[0] > idle_limit:
            ended = "timeout" if now - started > timeout else "stalled"
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
            break
        time.sleep(0.5)
    try:
        os.killpg(process.pid, signal.SIGKILL)  # anything the session left running in the background
    except (ProcessLookupError, PermissionError):
        pass
    for reader in readers:
        reader.join(timeout=5)
    return "".join(out), "".join(err), process.returncode if ended == "exited" else None, ended


def tidy_project_folder(workspace: Path, projects: Path | None = None) -> None:
    """Claude Code makes an empty per-project folder for every working directory; remove it if still empty."""
    base = projects or Path.home() / ".claude" / "projects"
    folder = base / re.sub(r"[^A-Za-z0-9]", "-", str(workspace))
    for path in (folder / "memory", folder):
        try:
            path.rmdir()
        except OSError:
            return


def run_session(model: str, workspace: Path, prompt: str, receipts: Path, *, timeout: float = 900,
                idle_limit: float = 600, hide: Sequence[Path] = (REPO,)) -> dict:
    """Run one native session in workspace and return its record. Raw events are kept under receipts."""
    provider, model_id = PROVIDERS[model], MODEL_IDS[model]
    receipts.mkdir(parents=True, exist_ok=True)
    hidden = tuple(Path(path).resolve() for path in hide)
    if provider == "claude":
        command, stdin = claude_command(model_id, prompt, hidden), None
    else:
        command, stdin = codex_command(model_id, hidden, user_skill_files(Path.home())), prompt
    started = time.monotonic()
    stdout, stderr, returncode, ended = _run(command, workspace, stdin, timeout, idle_limit)
    seconds = round(time.monotonic() - started, 1)
    if provider == "claude":
        tidy_project_folder(Path(workspace).resolve())
    (receipts / "events.jsonl").write_text(stdout, encoding="utf-8")
    (receipts / "stderr.txt").write_text(stderr[-20000:], encoding="utf-8")
    parsed = (parse_claude if provider == "claude" else parse_codex)(stdout)
    status = "stalled" if ended == "stalled" else classify(provider, model_id, parsed, returncode, stderr,
                                                           ended == "timeout")
    unfinished = status != "completed" and not parsed["finished"]
    if unfinished and network_failure(parsed["error"], stderr, error_events(stdout)):
        status = "network_error"
    identity = "provider_reported" if parsed["served_models"] == [model_id] else "requested_only"
    return {**parsed, "status": status, "seconds": seconds, "model": model, "model_id": model_id,
            "provider": provider, "model_identity": identity, "effort": EFFORT, "returncode": returncode,
            "python": "trial-env" if (pyenv.BIN / "python3").exists() else "host",
            "error": parsed["error"][:2000]}
