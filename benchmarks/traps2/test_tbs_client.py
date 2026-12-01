"""The TBS launcher: command lines, the sandbox, the prompt, the session folder, the tool copy, skill use."""
import hashlib
import inspect
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

from benchmarks.traps import native_client
from benchmarks.traps2 import tbs_client as tc

SONNET = native_client.MODEL_IDS["sonnet"]
TERRA = native_client.MODEL_IDS["terra"]
CONTAINER = "ab" * 32
SERVER = {"command": "/usr/bin/python3",
          "args": ["-I", "/t/container_tool.py", CONTAINER, "/t/calls.jsonl", "3600", "12.5"]}
HIDDEN = (native_client.REPO, Path.home() / ".cache" / "sciskills", Path.home() / "Downloads" / "sciskills")


def lines(*events):
    return "\n".join(json.dumps(event) for event in events)


def shell_use(command):
    return {"type": "tool_use", "name": "mcp__ledger__shell", "input": {"command": command}}


CLAUDE_STREAM = lines(
    {"type": "system", "subtype": "init", "model": SONNET, "apiKeySource": "none", "skills": ["stats-sanity"]},
    {"type": "assistant", "message": {"model": SONNET, "content": [
        {"type": "tool_use", "name": "Skill", "input": {"skill": "sciskills-start-here"}},
        shell_use("python3 /opt/sciskills/skills/stats-sanity/scripts/stats_scan.py /app")]}},
    {"type": "result", "result": "Wrote /app/result.npz", "is_error": False, "num_turns": 3,
     "modelUsage": {SONNET: {}}, "usage": {"output_tokens": 9}},
)
CLAUDE_CUT = lines(
    {"type": "system", "subtype": "init", "model": SONNET, "apiKeySource": "none", "skills": []},
    {"type": "assistant", "message": {"model": SONNET, "content": [shell_use("python3 fit.py")]}},
)
CODEX_STREAM = lines(
    {"type": "thread.started", "thread_id": "t"},
    {"type": "item.completed", "item": {"type": "mcp_tool_call", "server": "ledger", "tool": "shell"}},
    {"type": "item.completed", "item": {"type": "agent_message", "text": "Saved the fit."}},
    {"type": "turn.completed", "usage": {"output_tokens": 7}},
)


def values_after(command, flag):
    return [command[i + 1] for i, word in enumerate(command) if word == flag]


def server_of(command):
    """The tool server a command line configures, whichever client it is for."""
    if "--mcp-config" in command:
        return json.loads(command[command.index("--mcp-config") + 1])["mcpServers"]["ledger"]
    prefix = "mcp_servers.ledger.args="
    args = next(word for word in command if word.startswith(prefix))
    return {"args": json.loads(args[len(prefix):])}


def fake_run(stdout, *, ended="exited", returncode=0, commands=()):
    """A stand-in for native_client._run: the 'session' runs commands by writing the tool's call log."""
    seen = []

    def run(command, cwd, stdin, timeout, idle_limit):
        args = server_of(command)["args"]
        tool = Path(args[1])
        seen.append({"command": list(command), "cwd": cwd, "stdin": stdin, "timeout": timeout,
                     "idle_limit": idle_limit, "args": args, "tool_bytes": tool.read_bytes(), "now": time.monotonic()})
        with Path(args[3]).open("a", encoding="utf-8") as log:
            for code in commands:
                log.write(json.dumps({"code": code, "status": 0, "output": "ok"}) + "\n")
        return stdout, "warning\n", returncode, ended

    run.seen = seen
    return run


class CommandTest(unittest.TestCase):
    def test_claude_has_the_skill_tool_and_the_container_shell_and_nothing_else(self):
        cmd = tc.claude_command(SONNET, "do it", HIDDEN, SERVER, 3600)
        self.assertEqual(cmd[:2], ["/usr/bin/sandbox-exec", "-p"])
        self.assertEqual(values_after(cmd, "-p")[1], "do it")
        self.assertEqual(values_after(cmd, "--tools"), ["Skill"])
        self.assertEqual(cmd[cmd.index("--allowedTools") + 1:], ["Skill", "mcp__ledger__shell"])
        self.assertEqual(json.loads(cmd[cmd.index("--mcp-config") + 1]), {"mcpServers": {"ledger": SERVER}})
        joined = " ".join(cmd)
        for flag in ("--strict-mcp-config", "--setting-sources project", "--permission-mode acceptEdits",
                     "--output-format stream-json", "--verbose", "--no-session-persistence",
                     f"--model {SONNET}", f"--effort {native_client.EFFORT}"):
            self.assertIn(flag, joined)

    def test_claude_waits_for_a_tool_call_as_long_as_the_session_may_last(self):
        cmd = tc.claude_command(SONNET, "do it", HIDDEN, SERVER, 3600)
        self.assertEqual(cmd[3:5], ["/usr/bin/env", "MCP_TOOL_TIMEOUT=3620000"])
        self.assertTrue(cmd[5].endswith("claude"))
        self.assertEqual(cmd[6], "-p")

    def test_claude_sandbox_denies_the_three_hidden_paths(self):
        self.assertEqual(tuple(tc.HIDE), HIDDEN)
        profile = tc.claude_command(SONNET, "do it", tc.HIDE, SERVER, 3600)[2]
        self.assertTrue(profile.startswith("(version 1)(allow default)(deny file-read* file-write* "))
        for path in (native_client.REPO, Path.home() / ".cache/sciskills", Path.home() / "Downloads/sciskills"):
            self.assertIn(f'(subpath "{path}")', profile)

    def test_codex_has_no_shell_of_its_own_and_the_container_shell_approved(self):
        cmd = tc.codex_command(TERRA, HIDDEN, ("/h/.agents/skills/a/SKILL.md",), SERVER, 3600)
        self.assertEqual(cmd[:2], ["codex", "exec"])
        self.assertEqual(cmd[-1], "-")
        for feature in ("plugins", "apps", "memories", "hooks", "shell_tool", "unified_exec"):
            self.assertIn(feature, values_after(cmd, "--disable"))
        settings = values_after(cmd, "-c")
        for setting in ('web_search="disabled"', 'mcp_servers.ledger.command="/usr/bin/python3"',
                        "mcp_servers.ledger.args=" + json.dumps(SERVER["args"]),
                        'mcp_servers.ledger.tools.shell.approval_mode="approve"',
                        "mcp_servers.ledger.tool_timeout_sec=3620",
                        f'model_reasoning_effort="{native_client.EFFORT}"'):
            self.assertIn(setting, settings)
        joined = " ".join(cmd)
        self.assertIn('{path="/h/.agents/skills/a/SKILL.md",enabled=false}', joined)
        for path in HIDDEN:
            self.assertIn(f'"{path}"="none"', joined)
        for flag in ("--ignore-user-config", "--ephemeral", "--json", f"-m {TERRA}"):
            self.assertIn(flag, joined)
        self.assertNotIn("--dangerously-bypass-approvals-and-sandbox", cmd)
        self.assertFalse([word for word in settings if word.startswith("mcp_servers.ledger.env")])

    def test_a_docker_context_reaches_the_tool_and_nothing_else(self):
        plain = tc.server_config(Path("/t/tool.py"), CONTAINER, Path("/t/calls.jsonl"), 600, 99.5, None)
        self.assertEqual(plain, {"command": sys.executable,
                                 "args": ["-I", "/t/tool.py", CONTAINER, "/t/calls.jsonl", "600", "99.5"]})
        named = tc.server_config(Path("/t/tool.py"), CONTAINER, Path("/t/calls.jsonl"), 600, 99.5, "colima-x")
        self.assertEqual(named, {**plain, "env": {"DOCKER_CONTEXT": "colima-x"}})
        codex = tc.codex_command(TERRA, HIDDEN, (), named, 600)
        self.assertIn('mcp_servers.ledger.env.DOCKER_CONTEXT="colima-x"', values_after(codex, "-c"))
        claude = tc.claude_command(SONNET, "do it", HIDDEN, named, 600)
        self.assertFalse([word for word in claude if word.startswith("DOCKER_CONTEXT=")])

    def test_nothing_the_launcher_builds_knows_the_arm(self):
        for function in (tc.claude_command, tc.codex_command, tc.server_config, tc.run_session, tc.request):
            self.assertFalse({"arm", "condition"} & set(inspect.signature(function).parameters), function.__name__)
        same = [tc.claude_command(SONNET, "do it", HIDDEN, SERVER, 3600) for _ in range(2)]
        self.assertEqual(same[0], same[1])


class PromptTest(unittest.TestCase):
    def test_prompt_is_the_task_text_then_the_harness_paragraph(self):
        text = tc.request({"prompt": "Fit the model and write /app/result.npz.\n"}, 3600)
        harness = tc.HARNESS.format(minutes=60)
        self.assertEqual(text, "Fit the model and write /app/result.npz.\n\n" + harness)
        self.assertIn("60 minutes", harness)
        self.assertIn("10 minutes", tc.request({"prompt": "x"}, 600))

    def test_harness_paragraph_covers_the_container_rules_and_never_mentions_skills(self):
        harness = tc.HARNESS.lower()
        for phrase in ("`shell` tool", "container", "no network", "wall-clock", "graded", "early"):
            self.assertIn(phrase, harness)
        self.assertNotIn("skill", harness)
        self.assertNotIn("\n", tc.HARNESS)


class FolderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name) / "project"

    def tearDown(self):
        self.tmp.cleanup()

    def test_none_arm_is_an_empty_folder(self):
        self.assertIsNone(tc.prepare_folder(self.folder, "none", "sonnet"))
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_skills_arm_installs_skills_and_points_at_the_container_copy(self):
        skills = tc.prepare_folder(self.folder, "skills2", "sonnet")
        self.assertEqual(skills, self.folder / ".claude" / "skills")
        self.assertTrue((skills / "sciskills-start-here" / "SKILL.md").is_file())
        pointer = (self.folder / "CLAUDE.md").read_text()
        self.assertIn("load the `sciskills-start-here` skill", pointer)
        self.assertTrue(pointer.endswith("\n\n" + tc.CONTAINER_NOTE + "\n"))
        self.assertEqual(pointer.count(tc.CONTAINER_NOTE), 1)

    def test_codex_gets_its_own_skills_folder_and_pointer_file(self):
        skills = tc.prepare_folder(self.folder, "skills2", "terra")
        self.assertEqual(skills, self.folder / ".agents" / "skills")
        self.assertTrue((self.folder / "AGENTS.md").read_text().endswith(tc.CONTAINER_NOTE + "\n"))
        self.assertFalse((self.folder / "CLAUDE.md").exists())

    def test_container_note_says_where_and_how(self):
        self.assertEqual(tc.CONTAINER_SKILLS, "/opt/sciskills/skills")
        for phrase in (tc.CONTAINER_SKILLS, "shell tool", "read", "run"):
            self.assertIn(phrase, tc.CONTAINER_NOTE)

    def test_unknown_arm_is_refused(self):
        with self.assertRaises(ValueError):
            tc.prepare_folder(self.folder, "hint", "sonnet")


class SkillUseTest(unittest.TestCase):
    def test_reading_skill_md_loads_a_skill_and_any_other_file_counts_as_its_scripts(self):
        use = tc.skill_use(["cat /opt/sciskills/skills/sciskills-start-here/SKILL.md",
                            "python3 /opt/sciskills/skills/stats-sanity/scripts/stats_scan.py /app",
                            "head -40 /opt/sciskills/skills/chem-pitfalls/references/units.md && ls /app",
                            "cd /opt/sciskills/skills/teach-back && ls", "ls /opt/sciskills/skills",
                            "python3 fit.py --skills none"])
        self.assertEqual(use["skills_loaded"], ["sciskills-start-here"])
        self.assertEqual(use["skill_scripts"], ["chem-pitfalls", "stats-sanity"])
        self.assertEqual(use["skills_touched"], ["chem-pitfalls", "sciskills-start-here", "stats-sanity", "teach-back"])
        self.assertEqual(use["skill_shell_calls"], 5)

    def test_no_skill_use_in_ordinary_commands(self):
        use = tc.skill_use(["ls /app", "cat /app/skills/README.md", "python3 solve.py"])
        self.assertEqual(use, {"skills_loaded": [], "skill_scripts": [], "skills_touched": [], "skill_shell_calls": 0})


class SessionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.workspace = self.root / "project"
        self.workspace.mkdir()
        self.receipts = self.root / "receipts" / "attempt-1"

    def tearDown(self):
        self.tmp.cleanup()

    def session(self, model, run, cap=3600, **options):
        return tc.run_session(model, self.workspace, "Fit it.", self.receipts, container=CONTAINER, cap=cap,
                              run=run, **options)

    def test_tool_runs_from_a_private_copy_outside_the_repository(self):
        run = fake_run(CLAUDE_STREAM, commands=["ls /app"])
        result = self.session("sonnet", run)
        seen = run.seen[0]
        tool, log = Path(seen["args"][1]), Path(seen["args"][3])
        self.assertEqual(seen["args"][0], "-I")
        for path in (tool, log):
            self.assertNotIn(native_client.REPO, path.resolve().parents)
        self.assertEqual(seen["tool_bytes"], tc.TOOL_SOURCE.read_bytes())
        self.assertEqual(tc.TOOL_SOURCE, native_client.REPO / "benchmarks/research_review/container_tool.py")
        self.assertEqual(result["tool_sha256"], hashlib.sha256(tc.TOOL_SOURCE.read_bytes()).hexdigest())
        self.assertFalse(tool.exists())

    def test_tool_gets_the_container_the_cap_and_a_deadline_and_the_cli_the_same_cap(self):
        run = fake_run(CLAUDE_STREAM, commands=["ls /app"])
        self.session("sonnet", run, cap=600)
        seen = run.seen[0]
        self.assertEqual(seen["args"][2], CONTAINER)
        self.assertEqual(seen["args"][4], "600")
        self.assertAlmostEqual(float(seen["args"][5]), seen["now"] + 600, delta=5)
        self.assertEqual((seen["timeout"], seen["idle_limit"]), (600, 600))
        self.assertEqual(seen["cwd"], self.workspace)
        self.assertIsNone(seen["stdin"])
        self.assertIn("MCP_TOOL_TIMEOUT=620000", seen["command"])

    def test_receipts_keep_the_events_the_command_and_the_call_log(self):
        result = self.session("sonnet", fake_run(CLAUDE_STREAM, commands=["ls /app", "python3 fit.py"]))
        self.assertEqual((self.receipts / "events.jsonl").read_text(), CLAUDE_STREAM)
        self.assertEqual((self.receipts / "stderr.txt").read_text(), "warning\n")
        self.assertEqual(json.loads((self.receipts / "command.json").read_text())[0], "/usr/bin/sandbox-exec")
        logged = [json.loads(line) for line in (self.receipts / "calls.jsonl").read_text().splitlines()]
        self.assertEqual([row["code"] for row in logged], ["ls /app", "python3 fit.py"])
        self.assertEqual(result["shell_calls"], 2)

    def test_completed_session_reports_identity_reply_and_skill_use_from_both_routes(self):
        result = self.session("sonnet", fake_run(CLAUDE_STREAM, commands=[
            "cat /opt/sciskills/skills/units-and-dimensions/SKILL.md",
            "python3 /opt/sciskills/skills/stats-sanity/scripts/stats_scan.py /app"]))
        self.assertEqual((result["status"], result["cap_reached"]), ("completed", False))
        self.assertEqual(result["reply"], "Wrote /app/result.npz")
        self.assertEqual(result["skill_tool_calls"], ["sciskills-start-here"])
        self.assertEqual(result["skills_loaded"], ["sciskills-start-here", "units-and-dimensions"])
        self.assertEqual(result["skill_scripts"], ["stats-sanity"])
        self.assertEqual(result["skills_touched"], ["stats-sanity", "units-and-dimensions"])
        self.assertEqual((result["model"], result["model_id"], result["provider"]), ("sonnet", SONNET, "claude"))
        self.assertEqual((result["model_identity"], result["effort"]), ("provider_reported", native_client.EFFORT))
        self.assertNotIn("tools", result)

    def test_session_cut_at_the_cap_is_a_timeout_with_identity_from_the_stream(self):
        result = self.session("sonnet", fake_run(CLAUDE_CUT, ended="timeout", returncode=None,
                                                 commands=["python3 fit.py"]))
        self.assertEqual((result["status"], result["cap_reached"]), ("timeout", True))
        self.assertEqual((result["stream_models"], result["model_identity"]), ([SONNET], "provider_reported"))

    def test_a_brief_network_notice_does_not_unscore_a_session_that_ran_to_the_cap(self):
        def run(command, cwd, stdin, timeout, idle_limit):
            Path(server_of(command)["args"][3]).write_text(json.dumps({"code": "ls", "status": 0, "output": ""}))
            return CLAUDE_CUT, "stream disconnected before completion; retrying\n", None, "timeout"
        self.assertEqual(self.session("sonnet", run)["status"], "timeout")

    def test_session_that_ended_offline_is_a_network_error(self):
        offline = lines({"type": "turn.failed", "error": {"message": "stream disconnected before completion"}})
        result = self.session("terra", fake_run(offline, returncode=1, commands=["ls"]))
        self.assertEqual(result["status"], "network_error")

    def test_session_that_never_reached_the_container_is_not_final(self):
        result = self.session("sonnet", fake_run(CLAUDE_STREAM))
        self.assertEqual((result["status"], result["shell_calls"]), ("tool_unavailable", 0))
        silent = lines({"type": "system", "subtype": "init", "model": SONNET, "apiKeySource": "none"})
        cut = self.session("sonnet", fake_run(silent, ended="timeout", returncode=None))
        self.assertEqual((cut["status"], cut["shell_calls_started"]), ("tool_unavailable", 0))
        self.assertEqual(self.session("terra", fake_run(CODEX_STREAM))["status"], "tool_unavailable")

    def test_one_long_command_still_running_at_the_cap_is_a_scored_timeout(self):
        result = self.session("sonnet", fake_run(CLAUDE_CUT, ended="timeout", returncode=None))
        self.assertEqual((result["status"], result["shell_calls"], result["shell_calls_started"]), ("timeout", 0, 1))
        started = lines({"type": "item.started", "item": {"type": "mcp_tool_call", "server": "ledger",
                                                          "tool": "shell"}})
        codex = self.session("terra", fake_run(started, ended="timeout", returncode=None))
        self.assertEqual((codex["status"], codex["shell_calls_started"]), ("timeout", 1))

    def test_quota_keeps_its_own_status_even_with_no_shell_call(self):
        limit = lines({"type": "result", "is_error": True, "result": "You've hit your limit", "modelUsage": {}})
        self.assertEqual(self.session("sonnet", fake_run(limit, returncode=1))["status"], "quota_exhausted")

    def test_codex_gets_the_prompt_on_stdin(self):
        run = fake_run(CODEX_STREAM, commands=["cat /opt/sciskills/skills/sciskills-start-here/SKILL.md"])
        result = self.session("terra", run)
        self.assertEqual(run.seen[0]["stdin"], "Fit it.")
        self.assertEqual(run.seen[0]["command"][:2], ["codex", "exec"])
        self.assertEqual((result["status"], result["reply"]), ("completed", "Saved the fit."))
        self.assertEqual((result["skills_loaded"], result["shell_calls"]), (["sciskills-start-here"], 1))
        self.assertEqual((result["provider"], result["model_id"]), ("codex", TERRA))

    def test_anything_used_besides_the_container_shell_and_the_skill_tool_is_named(self):
        self.assertEqual(self.session("sonnet", fake_run(CLAUDE_STREAM, commands=["ls"]))["other_tools"], [])
        self.assertEqual(self.session("terra", fake_run(CODEX_STREAM, commands=["ls"]))["other_tools"], [])
        strayed = CLAUDE_STREAM + "\n" + lines({"type": "assistant", "message": {"model": SONNET, "content": [
            {"type": "tool_use", "name": "Bash", "input": {"command": "ls"}}]}})
        self.assertEqual(self.session("sonnet", fake_run(strayed, commands=["ls"]))["other_tools"], ["Bash"])
        patched = lines({"type": "item.completed", "item": {"type": "file_change", "changes": []}},
                        {"type": "item.completed", "item": {"type": "mcp_tool_call", "server": "x", "tool": "y"}})
        result = self.session("terra", fake_run(patched + "\n" + CODEX_STREAM, commands=["ls"]))
        self.assertEqual(result["other_tools"], ["file_change", "mcp:x.y"])

    def test_session_folder_inside_a_hidden_path_is_refused(self):
        run = fake_run(CLAUDE_STREAM, commands=["ls"])
        with self.assertRaises(ValueError):
            self.session("sonnet", run, hide=(self.root,))
        self.assertEqual(run.seen, [])


if __name__ == "__main__":
    unittest.main()
