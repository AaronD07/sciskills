"""The round-2 runner: grading, resuming, the hint prompt, time limits and how stages choose their jobs."""
import json
import tempfile
import unittest
from pathlib import Path

from benchmarks.traps.run import QuotaExhausted
from benchmarks.traps2 import bank2, families2, run2
from benchmarks.traps2.families2 import census_sample


def build(family, variant, seed):
    return bank2.build(family, variant, seed, cache=None)


def fake_session(answer_for):
    """A stand-in for native_client.run_session. answer_for maps the prompt to an answer dict or None."""
    calls = []

    def session(model, workspace, prompt, receipts, **limits):
        calls.append({"model": model, "prompt": prompt, "limits": limits,
                      "files": sorted(str(p.relative_to(workspace)) for p in workspace.rglob("*") if p.is_file())})
        answer = answer_for(prompt)
        if answer is not None:
            (workspace / "answer.json").write_text(json.dumps(answer))
            (workspace / "work.py").write_text("print('analysis')\n")
        receipts.mkdir(parents=True, exist_ok=True)
        return {"status": "completed", "seconds": 1.0, "reply": "done", "tools": [], "skills_loaded": [],
                "skill_scripts": [], "model": model, "provider": "claude"}

    session.calls = calls
    return session


def middle(interval):
    return sum(interval) / 2


class ExecuteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "receipts"
        self.task = build(census_sample, "L1", 11)
        self.field = self.task.key["mean_stay_nights"]
        self.job = run2.Job("screen", "census_sample", "L1", 11, "sonnet", "none", 1)

    def tearDown(self):
        self.tmp.cleanup()

    def run_job(self, job, session):
        return run2.execute(job, self.out, session=session, authenticate=dict, build=build)

    def test_grades_saves_and_resumes(self):
        session = fake_session(lambda prompt: {"mean_stay_nights": middle(self.field.trap)})
        record = self.run_job(self.job, session)
        self.assertEqual(record["grade"]["outcome"], "trap")
        self.assertEqual((record["arm"], record["lever"], record["is_trap"]), ("none", "estimand", True))
        self.assertEqual(record["key"]["mean_stay_nights"][1], list(self.field.correct))
        self.assertIn("work.py", record["files"])
        self.assertNotIn("stays.csv", record["files"])
        again = self.run_job(self.job, fake_session(lambda prompt: None))
        self.assertEqual(again["grade"]["outcome"], "trap")
        self.assertEqual(len(session.calls), 1)

    def test_session_gets_the_long_limit_with_no_shorter_idle_limit(self):
        session = fake_session(lambda prompt: None)
        record = self.run_job(self.job, session)
        self.assertEqual(session.calls[0]["limits"], {"timeout": run2.TIME_LIMIT, "idle_limit": run2.TIME_LIMIT})
        self.assertGreaterEqual(run2.TIME_LIMIT, 1800)
        self.assertEqual(record["grade"]["outcome"], "missing")
        self.assertEqual(record["time_limit"], run2.TIME_LIMIT)

    def test_hint_arm_changes_the_prompt_and_installs_nothing(self):
        session = fake_session(lambda prompt: {"mean_stay_nights": middle(self.field.correct)})
        hinted = run2.Job("dev", "census_sample", "L1", 11, "sonnet", "hint", 1)
        record = self.run_job(hinted, session)
        self.assertIn(census_sample.HINT, session.calls[0]["prompt"])
        self.assertEqual(session.calls[0]["files"], ["README.md", "stays.csv", "summarise.py"])
        self.assertEqual(record["grade"]["outcome"], "correct")

    def test_skills_arm_installs_skills_and_keeps_the_prompt(self):
        session = fake_session(lambda prompt: None)
        self.run_job(run2.Job("dev", "census_sample", "L1", 11, "sonnet", "skills2", 1), session)
        self.assertEqual(session.calls[0]["prompt"], self.task.prompt)
        self.assertTrue(any(name.startswith(".claude/skills/") for name in session.calls[0]["files"]))

    def test_quota_is_not_saved_and_raises(self):
        def limited(model, workspace, prompt, receipts, **_):
            return {"status": "quota_exhausted", "seconds": 1.0, "reply": "", "tools": [], "skills_loaded": [],
                    "skill_scripts": [], "model": model, "provider": "claude"}
        with self.assertRaises(QuotaExhausted):
            self.run_job(self.job, limited)
        self.assertFalse((self.out / self.job.path / "record.json").exists())


def record(model, family, outcome, *, variant="L1", seed=301, rep=1, arm="none", stage="screen"):
    return {"model": model, "family": family, "variant": variant, "seed": seed, "rep": rep, "arm": arm,
            "stage": stage, "status": "completed", "grade": {"outcome": outcome}}


def screen_round(model, family, outcomes, rep=1):
    slots = [(variant, seed) for variant in ("L1", "L2") for seed in bank2.SCREEN_SEEDS]
    return [record(model, family, outcome, variant=variant, seed=seed, rep=rep)
            for (variant, seed), outcome in zip(slots, outcomes)]


class StageTest(unittest.TestCase):
    families = (census_sample,)

    def test_first_screen_round_is_every_trap_task_once_per_model(self):
        jobs = run2.screen_jobs(self.families, ("sonnet", "terra"), [])
        self.assertEqual(len(jobs), 8)
        self.assertEqual({(j.arm, j.rep, j.stage) for j in jobs}, {("none", 1, "screen")})
        self.assertEqual({j.variant for j in jobs}, {"L1", "L2"})
        self.assertEqual({j.seed for j in jobs}, set(bank2.SCREEN_SEEDS))

    def test_second_round_only_where_the_first_left_it_open(self):
        records = (screen_round("sonnet", "census_sample", ["trap", "trap", "correct", "other"])
                   + screen_round("terra", "census_sample", ["correct", "correct", "correct", "trap"]))
        jobs = run2.screen_jobs(self.families, ("sonnet", "terra"), records)
        second = [j for j in jobs if j.rep == 2]
        self.assertEqual({j.model for j in second}, {"sonnet"})
        self.assertEqual(len(second), 4)

    def test_a_decided_pair_gets_no_more_screening_sessions(self):
        records = screen_round("terra", "census_sample", ["correct", "correct", "correct"])
        self.assertFalse([j for j in run2.screen_jobs(self.families, ("terra",), records)])
        kept = (screen_round("sonnet", "census_sample", ["trap"] * 4)
                + screen_round("sonnet", "census_sample", ["trap", "trap"], rep=2))
        self.assertFalse([j for j in run2.screen_jobs(self.families, ("sonnet",), kept)])

    def test_no_second_round_until_the_first_is_complete(self):
        records = screen_round("sonnet", "census_sample", ["trap", "trap", "trap"])
        self.assertFalse([j for j in run2.screen_jobs(self.families, ("sonnet",), records) if j.rep == 2])

    def test_dev_runs_every_arm_on_fresh_seeds_for_kept_pairs_only(self):
        records = (screen_round("sonnet", "census_sample", ["trap"] * 4)
                   + screen_round("sonnet", "census_sample", ["trap", "other", "correct", "trap"], rep=2)
                   + screen_round("terra", "census_sample", ["correct"] * 4))
        jobs = run2.dev_jobs(self.families, ("sonnet", "terra"), records)
        self.assertEqual({j.model for j in jobs}, {"sonnet"})
        self.assertEqual(len(jobs), 4 * len(bank2.DEV_SEEDS) * 3)
        self.assertEqual({j.arm for j in jobs}, {"none", "hint", "skills2"})
        self.assertEqual({j.seed for j in jobs}, set(bank2.DEV_SEEDS))
        self.assertEqual({j.variant for j in jobs}, set(families2.VARIANTS))

    def test_smoke_covers_every_arm_on_a_seed_no_stage_uses(self):
        jobs = run2.smoke_jobs(("sonnet", "terra"))
        self.assertEqual({(j.model, j.arm) for j in jobs},
                         {(m, a) for m in ("sonnet", "terra") for a in ("none", "hint", "skills2")})
        self.assertFalse({j.seed for j in jobs} & set(bank2.SCREEN_SEEDS + bank2.DEV_SEEDS))


class ReviewTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "receipts"
        task = build(census_sample, "L1", 311)
        self.field = task.key["mean_stay_nights"]
        self.draft_job = run2.Job("dev", "census_sample", "L1", 311, "terra", "none", 1)
        self.draft = run2.execute(self.draft_job, self.out, authenticate=dict, build=build,
                                  session=fake_session(lambda prompt: {"mean_stay_nights": middle(self.field.trap)}))

    def tearDown(self):
        self.tmp.cleanup()

    def test_every_finished_unaided_draft_gets_a_plain_and_a_skills_review(self):
        other = [{**self.draft, "arm": "hint"}, {**self.draft, "answer_text": None, "variant": "L2"},
                 {**self.draft, "status": "timeout", "variant": "C1"}]
        jobs = run2.review_jobs([self.draft, *other])
        self.assertEqual({(j.stage, j.arm, j.parent) for j in jobs},
                         {("review", "review-plain", self.draft["path"]),
                          ("review", "review-skills2", self.draft["path"])})

    def test_a_review_starts_from_the_drafts_files_and_asks_for_a_review(self):
        session = fake_session(lambda prompt: {"mean_stay_nights": middle(self.field.correct)})
        job = run2.Job("review", "census_sample", "L1", 311, "terra", "review-skills2", 1,
                       parent=self.draft["path"])
        record = run2.execute(job, self.out, session=session, authenticate=dict, build=build)
        call = session.calls[0]
        self.assertIn("review your work", call["prompt"])
        self.assertIn("mean length of stay per admission", call["prompt"])
        self.assertIn("answer.json", call["files"])
        self.assertIn("work.py", call["files"])
        self.assertTrue(any(name.startswith(".agents/skills/") for name in call["files"]))
        self.assertEqual((record["grade"]["outcome"], record["parent"]), ("correct", self.draft["path"]))

    def test_a_plain_review_installs_nothing(self):
        session = fake_session(lambda prompt: None)
        job = run2.Job("review", "census_sample", "L1", 311, "terra", "review-plain", 1, parent=self.draft["path"])
        run2.execute(job, self.out, session=session, authenticate=dict, build=build)
        self.assertFalse(any(name.startswith(".agents") or name == "AGENTS.md" for name in session.calls[0]["files"]))


class FamilySetTest(unittest.TestCase):
    def test_sets_name_the_probes_and_the_escalation(self):
        self.assertEqual(tuple(f.NAME for f in run2.family_set("probes")), families2.PROBES)
        self.assertEqual(tuple(f.NAME for f in run2.family_set("escalation")), families2.ESCALATION)
        with self.assertRaises(ValueError):
            run2.family_set("everything")


class WaveTest(unittest.TestCase):
    def test_a_quota_stop_ends_one_provider_and_reports_it(self):
        jobs = [run2.Job("screen", "census_sample", "L1", 301, model, "none", 1) for model in ("sonnet", "terra")]

        def runner(job, out):
            if job.model == "terra":
                raise QuotaExhausted("terra: limit")
            return {"path": str(job.path), "status": "completed", "grade": {"outcome": "trap"}, "seconds": 1.0,
                    "skills_loaded": []}

        with tempfile.TemporaryDirectory() as tmp:
            code = run2.run_wave(jobs, Path(tmp), claude_workers=1, codex_workers=1, seed=1, runner=runner,
                                 report=lambda line: None)
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
