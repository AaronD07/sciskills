"""Launch one subscription session whose only place to work is a Terminal-Bench-Science task container.

The session runs in a host folder that holds nothing (arm none) or the installed skills (arm skills2). The model
gets one MCP tool, `shell`, which runs commands inside the container, and the client's own way of loading skills
(the Skill tool in Claude Code, project skill discovery in Codex). No host shell, no file tools, no web. The
command line is the same for both arms; they differ only in what the folder and the container hold.

Used by benchmarks/traps2/tbs.py. Tests need neither Docker nor a client:

    python3 -m unittest benchmarks.traps2.test_tbs_client
"""

from collections.abc import Callable, Mapping, Sequence
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time

from benchmarks.research_review import container_tool
from benchmarks.traps import conditions, native_client
from benchmarks.traps.run import FINAL

TOOL_SOURCE = Path(container_tool.__file__).resolve()
SERVER, TOOL = "ledger", "shell"
CLAUDE_TOOLS = "Skill"
CLAUDE_ALLOWED = ("Skill", f"mcp__{SERVER}__{TOOL}")
CODEX_SHELL_OFF = ("shell_tool", "unified_exec")
TOOL_GRACE = 20  # seconds a client waits beyond a call's own limit, as research_review/client.py does
CALL_LOG = "calls.jsonl"
HIDE = (native_client.REPO, Path.home() / ".cache" / "sciskills", Path.home() / "Downloads" / "sciskills")
ARMS = ("none", "skills2")  # also the names conditions.prepare knows them by
CONTAINER_SKILLS = "/opt/sciskills/skills"
_SKILL = re.escape(CONTAINER_SKILLS) + r"/([a-z0-9][a-z0-9-]*)"
SKILL_READ = re.compile(_SKILL + r"/SKILL\.md")
SKILL_OTHER = re.compile(_SKILL + r"/(?!SKILL\.md)[\w.-]")
SKILL_ANY = re.compile(_SKILL)

CONTAINER_NOTE = (
    f"The same skills are also installed inside the task container, at {CONTAINER_SKILLS}/<skill-name>/. The work "
    "for this project happens in that container, so read a skill's files and run its scripts there with the shell "
    f"tool, for example `cat {CONTAINER_SKILLS}/<skill-name>/SKILL.md`.")
HARNESS = (
    "How this session works: you are working inside the task's container, and the `shell` tool is your only way to "
    "act there. Every command, file read and file write goes through it. The working directory, the data and the "
    "output paths are as the task describes, and files persist between calls. The container has no network access. "
    "A call returns when its command ends, so pass `timeout_seconds` for anything that might run long. The session "
    "ends after {minutes} minutes of wall-clock time, and whatever is in the container at that moment is graded as "
    "it stands, so write the required outputs early and keep them updated as your work improves.")


def request(task: Mapping, cap: int) -> str:
    """The task's own instruction followed by the fixed harness paragraph. Arms never change it."""
    return task["prompt"].rstrip() + "\n\n" + HARNESS.format(minutes=cap // 60)


def prepare_folder(folder: Path, arm: str, model: str) -> Path | None:
    """Create the session folder. Returns the installed skills folder when the arm installs one, else None."""
    if arm not in ARMS:
        raise ValueError(f"unknown arm {arm!r}")
    conditions.prepare(folder, {}, arm, model)
    if arm == "none":
        return None
    provider = native_client.PROVIDERS[model]
    pointer = folder / conditions.POINTER_FILE[provider]
    installed = pointer.read_text(encoding="utf-8").rstrip("\n")
    pointer.write_text(f"{installed}\n\n{CONTAINER_NOTE}\n", encoding="utf-8")
    return folder / conditions.SKILLS_DIR[provider]


def server_config(tool: Path, container: str, log: Path, cap: int, deadline: float, context: str | None) -> dict:
    """How a client starts the shell tool. The tool stops running commands at the monotonic deadline."""
    config = {"command": sys.executable, "args": ["-I", str(tool), container, str(log), str(cap), str(deadline)]}
    return {**config, "env": {"DOCKER_CONTEXT": context}} if context else config


def claude_command(model_id: str, prompt: str, hide: Sequence[Path], server: Mapping, cap: int) -> list[str]:
    """Claude Code with the Skill tool and the container shell only, unable to read or write the hidden paths."""
    binary = shutil.which("claude") or str(Path.home() / ".local/bin/claude")
    denies = " ".join("(subpath " + json.dumps(str(path)) + ")" for path in hide)
    profile = "(version 1)(allow default)(deny file-read* file-write* " + denies + ")"
    wait = f"MCP_TOOL_TIMEOUT={(cap + TOOL_GRACE) * 1000}"  # native_client._run fixes the environment; env adds this
    return ["/usr/bin/sandbox-exec", "-p", profile, "/usr/bin/env", wait, binary, "-p", prompt, "--model", model_id,
            "--effort", native_client.EFFORT, "--output-format", "stream-json", "--verbose",
            "--no-session-persistence", "--setting-sources", "project", "--strict-mcp-config",
            "--mcp-config", json.dumps({"mcpServers": {SERVER: server}}), "--permission-mode", "acceptEdits",
            "--tools", CLAUDE_TOOLS, "--allowedTools", *CLAUDE_ALLOWED]


def codex_command(model_id: str, hide: Sequence[Path], user_skills: Sequence[str], server: Mapping,
                  cap: int) -> list[str]:
    """The native Codex command with its own shell switched off and the container shell configured and approved."""
    *base, stdin_marker = native_client.codex_command(model_id, hide, user_skills)
    extra = [word for feature in CODEX_SHELL_OFF for word in ("--disable", feature)]
    settings = [f"{key}={json.dumps(server[key])}" for key in ("command", "args")]
    settings += [f"env.{name}={json.dumps(value)}" for name, value in server.get("env", {}).items()]
    settings += [f'tools.{TOOL}.approval_mode="approve"', f"tool_timeout_sec={cap + TOOL_GRACE}"]
    for setting in settings:
        extra += ["-c", f"mcp_servers.{SERVER}.{setting}"]
    return [*base, *extra, stdin_marker]


def skill_use(commands: Sequence[str]) -> dict:
    """Container skills the shell commands read (SKILL.md), used (any other file under one) or named at all."""
    def names(pattern: re.Pattern) -> list[str]:
        return sorted({name for text in commands for name in pattern.findall(text)})
    return {"skills_loaded": names(SKILL_READ), "skill_scripts": names(SKILL_OTHER),
            "skills_touched": names(SKILL_ANY),
            "skill_shell_calls": sum(CONTAINER_SKILLS in text for text in commands)}


def _inside(path: Path, roots: Sequence[Path]) -> bool:
    return any(path == root or root in path.parents for root in roots)


def _keep(receipts: Path, log: Path, command: Sequence[str], stdout: str, stderr: str) -> list[str]:
    """Store the raw session under receipts, move the tool's call log in, and return the commands it ran."""
    receipts.mkdir(parents=True, exist_ok=True)
    (receipts / "events.jsonl").write_text(stdout, encoding="utf-8")
    (receipts / "stderr.txt").write_text(stderr[-20000:], encoding="utf-8")
    (receipts / "command.json").write_text(json.dumps(list(command), indent=1), encoding="utf-8")
    if not log.is_file():
        return []
    kept = Path(shutil.move(log, receipts / CALL_LOG))
    rows = native_client._events(kept.read_text(encoding="utf-8", errors="replace"))
    return [str(row.get("code", "")) for row in rows]


def _messages(stdout: str) -> list[dict]:
    events = [event for event in native_client._events(stdout) if event.get("type") == "assistant"]
    return [event["message"] for event in events if isinstance(event.get("message"), dict)]


def _stream_models(stdout: str) -> list[str]:
    """Models named on Claude's assistant messages: the only identity evidence when the cap ends a session."""
    return sorted({message["model"] for message in _messages(stdout) if message.get("model")})


def _tool_uses(stdout: str) -> list[dict]:
    blocks = [block for message in _messages(stdout) for block in message.get("content") or []]
    return [block for block in blocks if isinstance(block, dict) and block.get("type") == "tool_use"]


def _skill_tool_calls(stdout: str) -> list[str]:
    """Skills Claude loaded through its Skill tool. Codex has no such tool; it reads SKILL.md with the shell."""
    inputs = [block.get("input") or {} for block in _tool_uses(stdout) if block.get("name") == "Skill"]
    return sorted({str(given.get("skill") or given.get("command") or "").lstrip("/") for given in inputs} - {""})


def _ours(item: Mapping) -> bool:
    return item.get("type") == "mcp_tool_call" and (item.get("server"), item.get("tool")) == (SERVER, TOOL)


def _items(stdout: str, kind: str) -> list[dict]:
    return [event.get("item") or {} for event in native_client._events(stdout) if event.get("type") == kind]


def _shell_attempts(provider: str, stdout: str) -> int:
    """Shell calls the client began, by its own events. A call still running at the cap never reaches the log."""
    if provider == "claude":
        return sum(block.get("name") == CLAUDE_ALLOWED[1] for block in _tool_uses(stdout))
    return sum(_ours(item) for item in _items(stdout, "item.started"))


def _other_tools(provider: str, stdout: str) -> list[str]:
    """Whatever a session used besides the container shell and the Skill tool. There should be nothing."""
    if provider == "claude":
        return sorted({str(block.get("name")) for block in _tool_uses(stdout)} - set(CLAUDE_ALLOWED))
    strangers = [item for item in _items(stdout, "item.completed")
                 if not _ours(item) and item.get("type") not in (None, "reasoning", "agent_message", "error")]
    return sorted({f"mcp:{item.get('server')}.{item.get('tool')}" if item["type"] == "mcp_tool_call"
                   else str(item["type"]) for item in strangers})


def _status(provider: str, model_id: str, parsed: Mapping, returncode: int | None, stdout: str, stderr: str,
            ended: str) -> str:
    """native_client's statuses. A session cut at the cap is expected here, so only the client's own last events,
    not a stray notice in stderr, can turn that into a network failure."""
    if ended == "stalled":
        return "stalled"
    status = native_client.classify(provider, model_id, parsed, returncode, stderr, ended == "timeout")
    if status == "completed" or parsed["finished"]:
        return status
    tail = "" if ended == "timeout" else stderr
    offline = native_client.network_failure(parsed["error"], tail, native_client.error_events(stdout))
    return "network_error" if offline else status


def _record(model: str, stdout: str, stderr: str, returncode: int | None, ended: str,
            commands: Sequence[str]) -> dict:
    provider, model_id = native_client.PROVIDERS[model], native_client.MODEL_IDS[model]
    parsed = (native_client.parse_claude if provider == "claude" else native_client.parse_codex)(stdout)
    status = _status(provider, model_id, parsed, returncode, stdout, stderr, ended)
    attempts = _shell_attempts(provider, stdout)
    if status in FINAL and not commands and (status == "completed" or not attempts):
        status = "tool_unavailable"  # nothing ran in the container, so there is nothing to grade
    use, stream, by_tool = skill_use(commands), _stream_models(stdout), _skill_tool_calls(stdout)
    served = parsed["served_models"] or stream
    # native_client's own skill fields read host paths and take /opt/sciskills/skills/x/y for a skill named
    # "skills"; skill use is counted here instead, from the Skill tool calls and the tool's call log.
    kept = {key: value for key, value in parsed.items() if key not in ("tools", "skills_loaded", "skill_scripts")}
    return {**kept, **use, "skill_tool_calls": by_tool, "other_tools": _other_tools(provider, stdout),
            "skills_loaded": sorted({*by_tool, *use["skills_loaded"]}),
            "status": status, "cap_reached": ended == "timeout", "shell_calls": len(commands),
            "shell_calls_started": attempts,
            "model": model, "model_id": model_id, "provider": provider, "stream_models": stream,
            "model_identity": "provider_reported" if served == [model_id] else "requested_only",
            "effort": native_client.EFFORT, "returncode": returncode, "error": parsed["error"][:2000]}


def run_session(model: str, workspace: Path, prompt: str, receipts: Path, *, container: str, cap: int,
                hide: Sequence[Path] = HIDE, run: Callable = native_client._run) -> dict:
    """Run one session in workspace against container; the client is killed at the cap. Receipts keep the raw
    events, the command line and the tool's call log. The caller owns the container and its snapshot."""
    provider, model_id = native_client.PROVIDERS[model], native_client.MODEL_IDS[model]
    hidden = tuple(Path(path).resolve() for path in hide)
    with tempfile.TemporaryDirectory(prefix="tbs-tool-") as tmp:
        private = Path(tmp).resolve()
        if _inside(private, hidden) or _inside(Path(workspace).resolve(), hidden):
            raise ValueError("the session folder and the tool copy must be outside every hidden path")
        tool = private / TOOL_SOURCE.name  # the repository is unreadable to the session, so the tool runs from here
        shutil.copyfile(TOOL_SOURCE, tool)
        tool_hash = hashlib.sha256(tool.read_bytes()).hexdigest()
        server = server_config(tool, container, private / CALL_LOG, cap, time.monotonic() + cap,
                               os.environ.get("DOCKER_CONTEXT"))
        if provider == "claude":
            command, stdin = claude_command(model_id, prompt, hidden, server, cap), None
        else:
            user_skills = native_client.user_skill_files(Path.home())
            command, stdin = codex_command(model_id, hidden, user_skills, server, cap), prompt
        started = time.monotonic()
        stdout, stderr, returncode, ended = run(command, workspace, stdin, cap, cap)
        seconds = round(time.monotonic() - started, 1)
        commands = _keep(receipts, private / CALL_LOG, command, stdout, stderr)
    if provider == "claude":
        native_client.tidy_project_folder(Path(workspace).resolve())
    return {**_record(model, stdout, stderr, returncode, ended, commands), "seconds": seconds,
            "tool_sha256": tool_hash}
