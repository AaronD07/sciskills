import json
import tempfile
import unittest
from pathlib import Path

from benchmarks.traps import families, run


def fake_session(reply_answer):
    """A stand-in for native_client.run_session that writes a fixed answer.json."""
    calls = []

    def session(model, workspace, prompt, receipts, **_):
        calls.append({"model": model, "prompt": prompt, "files": sorted(p.name for p in workspace.iterdir())})
        if reply_answer is not None:
            (workspace / "answer.json").write_text(json.dumps(reply_answer))
            (workspace / "work.py").write_text("print('analysis')\n")
        receipts.mkdir(parents=True, exist_ok=True)
        return {"status": "completed", "seconds": 1.0, "reply": "done", "tools": [], "skills_loaded": [],
                "skill_scripts": [], "model": model, "provider": "claude"}

    session.calls = calls
    return session


class RunTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "receipts"
        self.task = families.get("unit_site").build("L2", 101)
        self.job = run.Job("stage1", "unit_site", "L2", 101, "haiku", "none", 1)

    def tearDown(self):
        self.tmp.cleanup()

    def test_execute_grades_and_saves_a_resumable_record(self):
        trap_value = sum(self.task.key["mean_dose_mg"].trap) / 2
        session = fake_session({"mean_dose_mg": trap_value})
        record = run.execute(self.job, self.out, session=session, authenticate=dict)
        self.assertEqual(record["grade"]["outcome"], "trap")
        self.assertEqual(record["task_id"], "unit_site-L2-s101")
        self.assertIn("work.py", record["files"])
        self.assertNotIn("patients.csv", record["files"])
        self.assertTrue((self.out / self.job.path / "record.json").is_file())
        again = run.execute(self.job, self.out, session=fake_session(None), authenticate=dict)
        self.assertEqual(again["grade"]["outcome"], "trap")
        self.assertEqual(len(session.calls), 1)

    def test_missing_answer_is_graded_missing(self):
        record = run.execute(self.job, self.out, session=fake_session(None), authenticate=dict)
        self.assertEqual(record["grade"]["outcome"], "missing")

    def test_quota_is_not_saved_and_raises(self):
        def limited(model, workspace, prompt, receipts, **_):
            return {"status": "quota_exhausted", "seconds": 1.0, "reply": "", "tools": [], "skills_loaded": [],
                    "skill_scripts": [], "model": model, "provider": "claude"}
        with self.assertRaises(run.QuotaExhausted):
            run.execute(self.job, self.out, session=limited, authenticate=dict)
        self.assertFalse((self.out / self.job.path / "record.json").exists())

    def test_network_outage_stops_the_wave_without_a_record(self):
        def offline(model, workspace, prompt, receipts, **_):
            return {"status": "network_error", "seconds": 1.0, "reply": "", "tools": [], "skills_loaded": [],
                    "skill_scripts": [], "model": model, "provider": "claude"}
        with self.assertRaises(run.NetworkDown):
            run.execute(self.job, self.out, session=offline, authenticate=dict, pause=lambda seconds: None)
        self.assertFalse((self.out / self.job.path / "record.json").exists())

    def test_failed_subscription_check_is_a_network_stop(self):
        def broken():
            raise OSError("no route")
        with self.assertRaises(run.NetworkDown):
            run.execute(self.job, self.out, session=fake_session(None), authenticate=broken,
                        pause=lambda seconds: None)

    def test_earlier_attempt_folders_are_kept_when_a_job_is_rerun(self):
        folder = self.out / self.job.path
        (folder / "attempt-1").mkdir(parents=True)
        (folder / "attempt-1" / "events.jsonl").write_text("old")
        run.save(folder / "record.json", {"status": "cli_error"})
        run.execute(self.job, self.out, session=fake_session({"mean_dose_mg": 1.0}), authenticate=dict)
        self.assertEqual((folder / "prior-1-attempt-1" / "events.jsonl").read_text(), "old")

    def test_retryable_failures_are_retried(self):
        attempts = []

        def flaky(model, workspace, prompt, receipts, **_):
            attempts.append(1)
            status = "stalled" if len(attempts) < 2 else "completed"
            return {"status": status, "seconds": 1.0, "reply": "", "tools": [], "skills_loaded": [],
                    "skill_scripts": [], "model": model, "provider": "claude"}
        record = run.execute(self.job, self.out, session=flaky, authenticate=dict, pause=lambda seconds: None)
        self.assertEqual((record["status"], record["attempts"]), ("completed", 2))

    def test_review_job_starts_from_the_draft_files(self):
        draft = run.execute(self.job, self.out, session=fake_session({"mean_dose_mg": 1.0}), authenticate=dict)
        review = run.Job("stage3", "unit_site", "L2", 101, "haiku", "review-plain", 1, parent=str(self.job.path))
        session = fake_session({"mean_dose_mg": 2.0})
        record = run.execute(review, self.out, session=session, authenticate=dict, parent_root=self.out)
        self.assertIn("answer.json", session.calls[0]["files"])
        self.assertIn("work.py", session.calls[0]["files"])
        self.assertIn(self.task.prompt, session.calls[0]["prompt"])
        self.assertTrue(session.calls[0]["prompt"].startswith("Earlier"))
        self.assertEqual(record["parent"], str(self.job.path))
        self.assertEqual(draft["grade"]["outcome"], "other")

    def test_set_aside_sessions_are_never_loaded(self):
        for top in ("stage1", "_superseded"):
            folder = self.out / top / "t" / "haiku" / "none" / "r1"
            folder.mkdir(parents=True)
            (folder / "record.json").write_text('{"stage": "stage1", "status": "completed"}')
        self.assertEqual(len(run.load_records(self.out)), 1)

    def test_only_scored_records_feed_the_stage_builders(self):
        rows = [{"status": "completed", "stage": "stage1"}, {"status": "stalled", "stage": "stage1"},
                {"status": "timeout", "stage": "stage1"}, {"status": "cli_error", "stage": "stage2"}]
        self.assertEqual([r["status"] for r in run.scored(rows)], ["completed", "timeout"])

    def test_full_run_gives_each_model_its_registered_arms(self):
        tasks = [families.get("unit_site").build(v, 201) for v in ("L1", "L2", "clean")]
        jobs = run.full_jobs(tasks, ("haiku", "sonnet", "terra"))
        self.assertEqual({m: sum(j.model == m for j in jobs) for m in run.MODELS}, {"haiku": 12, "sonnet": 6, "terra": 12})
        self.assertEqual({j.condition for j in jobs if j.model == "sonnet"}, {"none", "skills2"})
        self.assertEqual({j.condition for j in jobs if j.model == "terra"}, {"none", "placebo", "skills", "skills2"})
        self.assertEqual({(j.stage, j.seed, j.rep) for j in jobs}, {("full", 201, 1)})

    def test_full_review_takes_every_baseline_draft_that_left_an_answer(self):
        def draft(model: str, condition: str = "none", answer: str | None = "{}", status: str = "completed",
                  variant: str = "L1") -> dict:
            return {"stage": "full", "family": "unit_site", "variant": variant, "seed": 201, "model": model,
                    "condition": condition, "rep": 1, "status": status, "answer_text": answer,
                    "path": f"full/unit_site-{variant}-s201/{model}/{condition}/r1"}
        records = [draft("haiku"), draft("haiku", variant="clean"), draft("sonnet"), draft("terra", answer=None),
                   draft("terra", condition="skills2"), draft("haiku", status="timeout", variant="L2")]
        jobs = run.full_review_jobs(records)
        self.assertEqual(sorted((j.model, j.variant, j.condition) for j in jobs),
                         [("haiku", v, arm) for v in ("L1", "clean") for arm in ("review-plain", "review-skills2")])
        self.assertEqual({j.stage for j in jobs}, {"full-review"})
        self.assertEqual({j.parent for j in jobs if j.variant == "L1"}, {"full/unit_site-L1-s201/haiku/none/r1"})

    def test_full_stages_wait_for_the_reservation(self):
        self.assertEqual(run.blocked("full", lambda: ["tasks has not been frozen"]), ["tasks has not been frozen"])
        self.assertEqual(run.blocked("full-review", lambda: []), [])
        self.assertEqual(run.blocked("stage1", lambda: ["tasks has not been frozen"]), [])

    def test_day_of_smoke_covers_every_arm_a_model_will_run(self):
        jobs = run.smoke_full_jobs(("haiku", "sonnet"))
        self.assertEqual(sorted((j.model, j.condition) for j in jobs),
                         [("haiku", arm) for arm in ("none", "placebo", "skills", "skills2")]
                         + [("sonnet", "none"), ("sonnet", "skills2")])
        self.assertEqual({(j.stage, j.seed) for j in jobs}, {("smoke-full", 101)})

    def test_stage_builders(self):
        tasks = [families.get("unit_site").build(v, 101) for v in ("L1", "L2", "clean")]
        stage1 = run.stage1_jobs(tasks, ("haiku", "terra"))
        self.assertEqual(len(stage1), 6)
        records = [{"family": "unit_site", "variant": "L1", "seed": 101, "model": "haiku", "condition": "none",
                    "rep": 1, "has_trap": True, "grade": {"outcome": "trap"}, "path": "stage1/x", "status": "completed"},
                   {"family": "unit_site", "variant": "L2", "seed": 101, "model": "haiku", "condition": "none",
                    "rep": 1, "has_trap": True, "grade": {"outcome": "correct"}, "path": "stage1/y", "status": "completed"},
                   {"family": "unit_site", "variant": "clean", "seed": 101, "model": "haiku", "condition": "none",
                    "rep": 1, "has_trap": False, "grade": {"outcome": "correct"}, "path": "stage1/c", "status": "completed"},
                   {"family": "unit_site", "variant": "L1", "seed": 101, "model": "terra", "condition": "none",
                    "rep": 1, "has_trap": True, "grade": {"outcome": "correct"}, "path": "stage1/z", "status": "completed"}]
        stage2 = run.stage2_jobs(tasks, records)
        self.assertEqual({j.model for j in stage2}, {"haiku"})
        self.assertEqual(len(stage2), 3 * 4)
        self.assertEqual(sorted({(j.condition, j.rep) for j in stage2}),
                         [("none", 2), ("placebo", 1), ("skills", 1), ("skills", 2)])
        for r in records:
            r["stage"] = "stage1"
        cost = run.cost_jobs(tasks, records)
        self.assertEqual({(j.model, j.condition, j.rep) for j in cost}, {("terra", "skills", 1)})
        self.assertEqual(len(cost), 3)
        stage3 = run.stage3_jobs(records)
        self.assertEqual(sorted((j.variant, j.condition, j.parent) for j in stage3),
                         [("L1", arm, "stage1/x") for arm in ("review-plain", "review-skills", "review-skills2")]
                         + [("clean", arm, "stage1/c") for arm in ("review-plain", "review-skills", "review-skills2")])


if __name__ == "__main__":
    unittest.main()
