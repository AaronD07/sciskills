"""The Haiku 5.5 rerun: the 64 round-one trap tasks, no skills and router v2, exactly as Haiku 4.5 ran them."""
import subprocess
import tempfile
import unittest
from pathlib import Path

from benchmarks.haiku55 import run
from benchmarks.traps import conditions, native_client


def at_freeze(path: str) -> str:
    return subprocess.run(["git", "show", f"{run.FREEZE}:{path}"], capture_output=True, text=True,
                          check=True, cwd=native_client.REPO).stdout


class JobsTest(unittest.TestCase):
    def test_64_trap_tasks_under_two_arms(self) -> None:
        jobs = run.jobs()
        self.assertEqual(len(jobs), 128)
        self.assertEqual({job.condition for job in jobs}, {"none", "skills2"})
        self.assertEqual({job.model for job in jobs}, {run.MODEL})
        self.assertEqual(len({job.task_id for job in jobs}), 64)

    def test_same_tasks_as_the_haiku_45_full_run(self) -> None:
        from benchmarks.traps import bank
        wanted = {(t.family, t.variant, t.seed) for t in bank.full_tasks() if t.has_trap}
        self.assertEqual({(j.family, j.variant, j.seed) for j in run.jobs()}, wanted)


class RegisterTest(unittest.TestCase):
    def test_haiku55_is_a_claude_model(self) -> None:
        run.register()
        self.assertEqual(native_client.MODEL_IDS[run.MODEL], "claude-haiku-5-5")
        self.assertEqual(native_client.PROVIDERS[run.MODEL], "claude")
        self.assertEqual(native_client.MODEL_IDS["haiku"], "claude-haiku-4-5-20251001")

    def test_router_v2_installs_the_frozen_packs(self) -> None:
        run.register()
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp) / "project"
            conditions.prepare(workspace, {"a.csv": "x\n1\n"}, "skills2", run.MODEL)
            router = workspace / ".claude/skills/sciskills-start-here/SKILL.md"
            self.assertEqual(router.read_text(encoding="utf-8"),
                             at_freeze("benchmarks/traps/revision/sciskills-start-here.SKILL.md"))
            pointer = (workspace / "CLAUDE.md").read_text(encoding="utf-8")
            self.assertIn(at_freeze("benchmarks/traps/revision/pointer.txt").strip(), pointer)


class CompareTest(unittest.TestCase):
    def test_pairs_and_counts(self) -> None:
        def row(task: str, arm: str, outcome: str) -> dict:
            return {"task_id": task, "family": task.split("-")[0], "condition": arm, "status": "completed",
                    "has_trap": True, "grade": {"outcome": outcome}}
        new = [row("a-L1-s1", "none", "correct"), row("b-L1-s1", "none", "trap")]
        old = [row("a-L1-s1", "none", "trap"), row("b-L1-s1", "none", "trap")]
        summary = run.compare(new, old, "none")
        self.assertEqual((summary["new"], summary["old"], summary["only_new"], summary["only_old"]), (1, 0, 1, 0))


if __name__ == "__main__":
    unittest.main()
