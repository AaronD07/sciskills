import json
import unittest
from pathlib import Path

from benchmarks.traps import native_client as nc

HAIKU = nc.MODEL_IDS["haiku"]


def lines(*events):
    return "\n".join(json.dumps(e) for e in events)


CLAUDE_OK = lines(
    {"type": "system", "subtype": "init", "model": HAIKU, "apiKeySource": "none",
     "skills": ["stats-sanity", "sciskills-start-here", "debug"], "mcp_servers": []},
    {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "name": "Skill", "input": {"skill": "sciskills-start-here"}},
        {"type": "tool_use", "name": "Read", "input": {"file_path": "/w/.claude/skills/stats-sanity/SKILL.md"}},
        {"type": "tool_use", "name": "Bash",
         "input": {"command": "python3 .claude/skills/stats-sanity/scripts/stats_scan.py ."}},
        {"type": "tool_use", "name": "Bash", "input": {"command": "python3 analysis.py"}}]}},
    {"type": "result", "result": "Done. accuracy 0.5", "is_error": False, "num_turns": 4,
     "duration_ms": 61000, "modelUsage": {HAIKU: {}}, "usage": {"output_tokens": 10}},
)
CODEX_OK = lines(
    {"type": "thread.started", "thread_id": "t"},
    {"type": "item.completed", "item": {"type": "agent_message", "text": "Working on it."}},
    {"type": "item.completed", "item": {"type": "command_execution", "exit_code": 0, "aggregated_output": "x",
                                        "command": "/bin/zsh -lc 'cat .agents/skills/units-and-dimensions/SKILL.md'"}},
    {"type": "item.completed", "item": {"type": "command_execution", "exit_code": 0, "aggregated_output": "y",
                                        "command": "/bin/zsh -lc 'python3 .agents/skills/numerics/unit_scan.py p.csv'"}},
    {"type": "item.completed", "item": {"type": "agent_message", "text": "Mean dose is 1125 mg."}},
    {"type": "turn.completed", "usage": {"input_tokens": 5, "output_tokens": 7}},
)


class CommandTest(unittest.TestCase):
    def test_claude_command_is_isolated_and_sandboxed(self):
        cmd = nc.claude_command(HAIKU, "do it", hide=(Path("/repo"),))
        self.assertEqual(cmd[0], "/usr/bin/sandbox-exec")
        self.assertIn('(subpath "/repo")', cmd[2])
        joined = " ".join(cmd)
        for flag in ("--setting-sources project", "--strict-mcp-config", "--no-session-persistence",
                     f"--model {HAIKU}", "--output-format stream-json"):
            self.assertIn(flag, joined)
        self.assertIn("Skill", cmd[cmd.index("--tools") + 1])

    def test_codex_command_disables_user_skills_and_hides_paths(self):
        cmd = nc.codex_command("gpt-6.1-terra", hide=(Path("/repo"),), user_skills=("/h/.agents/skills/a/SKILL.md",))
        joined = " ".join(cmd)
        self.assertIn('"/repo"="none"', joined)
        self.assertIn('{path="/h/.agents/skills/a/SKILL.md",enabled=false}', joined)
        for feature in ("plugins", "apps", "memories", "hooks"):
            self.assertIn(feature, cmd[cmd.index("--disable"):])
        self.assertIn("--ignore-user-config", cmd)
        self.assertNotIn("--dangerously-bypass-approvals-and-sandbox", cmd)
        self.assertEqual(cmd[-1], "-")

    def test_environment_is_an_allowlist(self):
        env = nc.clean_environment({"HOME": "/h", "PATH": "/bin", "ANTHROPIC_API_KEY": "k", "OPENAI_API_KEY": "k"})
        self.assertEqual(env, {"HOME": "/h", "PATH": "/bin"})


    def test_session_environment_puts_the_trial_python_first(self):
        env = nc.session_environment()
        self.assertNotIn("ANTHROPIC_API_KEY", env)
        if (nc.pyenv.BIN / "python3").exists():
            self.assertTrue(env["PATH"].startswith(str(nc.pyenv.BIN)))


    def test_empty_project_folders_are_removed_and_used_ones_kept(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            projects = Path(tmp)
            empty, used = projects / "-w-one-project", projects / "-w-two-project"
            (empty / "memory").mkdir(parents=True)
            (used / "memory").mkdir(parents=True)
            (used / "memory" / "note.md").write_text("kept")
            nc.tidy_project_folder(Path("/w/one/project"), projects)
            nc.tidy_project_folder(Path("/w/two/project"), projects)
            self.assertFalse(empty.exists())
            self.assertTrue((used / "memory" / "note.md").is_file())


class ParseTest(unittest.TestCase):
    def test_claude_stream(self):
        parsed = nc.parse_claude(CLAUDE_OK)
        self.assertEqual(parsed["reply"], "Done. accuracy 0.5")
        self.assertEqual(parsed["served_models"], [HAIKU])
        self.assertEqual(parsed["api_key_source"], "none")
        self.assertEqual(parsed["skills_loaded"], ["sciskills-start-here", "stats-sanity"])
        self.assertEqual(parsed["skill_scripts"], ["stats-sanity"])
        self.assertEqual(parsed["skills_available"], 3)
        self.assertEqual(len(parsed["tools"]), 4)
        self.assertFalse(parsed["error"])

    def test_codex_stream(self):
        parsed = nc.parse_codex(CODEX_OK)
        self.assertEqual(parsed["reply"], "Mean dose is 1125 mg.")
        self.assertEqual(parsed["skills_loaded"], ["units-and-dimensions"])
        self.assertEqual(parsed["skill_scripts"], ["numerics"])
        self.assertEqual(len(parsed["tools"]), 2)
        self.assertFalse(parsed["error"])

    def test_status_classification(self):
        ok = nc.parse_claude(CLAUDE_OK)
        self.assertEqual(nc.classify("claude", HAIKU, ok, 0, "", False), "completed")
        self.assertEqual(nc.classify("claude", HAIKU, ok, 0, "", True), "timeout")
        other = dict(ok, served_models=["claude-sonnet-5-5"])
        self.assertEqual(nc.classify("claude", HAIKU, other, 0, "", False), "model_identity_mismatch")
        keyed = dict(ok, api_key_source="ANTHROPIC_API_KEY")
        self.assertEqual(nc.classify("claude", HAIKU, keyed, 0, "", False), "not_subscription")
        limit = nc.parse_claude(lines({"type": "result", "is_error": True, "modelUsage": {},
                                       "result": "You've hit your limit"}))
        self.assertEqual(nc.classify("claude", HAIKU, limit, 1, "", False), "quota_exhausted")
        errored = dict(ok, error="API Error: overloaded")
        self.assertEqual(nc.classify("claude", HAIKU, errored, 0, "", False), "cli_error")
        empty = nc.parse_codex("")
        self.assertEqual(nc.classify("codex", "gpt-6.1-terra", empty, 1, "boom", False), "cli_error")
        failed = nc.parse_codex(lines({"type": "turn.failed", "error": {"message": "usage limit reached"}}))
        self.assertEqual(nc.classify("codex", "gpt-6.1-terra", failed, 1, "", False), "quota_exhausted")
        self.assertEqual(nc.classify("codex", "gpt-6.1-terra", nc.parse_codex(CODEX_OK), 0, "", False), "completed")


class NetworkTest(unittest.TestCase):
    def test_network_failures_are_recognised(self):
        self.assertTrue(nc.network_failure("API Error: Can't reach the API server (ENOTFOUND)", "", ""))
        self.assertTrue(nc.network_failure("", "", '{"type":"error","message":"Reconnecting... waiting for network"}'))
        self.assertTrue(nc.network_failure("", "Connection failed: error sending request", ""))
        self.assertFalse(nc.network_failure("model_not_found", "", '{"type":"turn.completed"}'))

    def test_more_offline_wordings_and_no_false_alarm_from_tool_output(self):
        for text in ("stream disconnected before completion", "error sending request for url (https://x)",
                     "Unable to connect to API", "connect ECONNREFUSED 1.2.3.4:443", "Request timed out"):
            self.assertTrue(nc.network_failure(text, "", ""), text)
        tool_output = lines({"type": "item.completed", "item": {"type": "command_execution", "exit_code": 1,
                             "command": "python3 fetch.py", "aggregated_output": "connection failed: retrying"}})
        self.assertEqual(nc.error_events(tool_output), "")
        offline = lines({"type": "error", "message": "Reconnecting... waiting for network"})
        self.assertIn("waiting for network", nc.error_events(offline))

    def test_network_failure_is_retryable_and_never_final(self):
        self.assertIn("network_error", nc.RETRYABLE)


if __name__ == "__main__":
    unittest.main()
