"""The TBS pilot runner: which tasks, which jobs, one job end to end with fakes, waves, controls, the report."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from benchmarks.traps.run import BACKOFF_SECONDS, MAX_ATTEMPTS, NetworkDown, QuotaExhausted
from benchmarks.traps2 import tbs, tbs_client

frontier, container_tool = tbs.frontier, tbs.container_tool  # through tbs, which must be imported before frontier

PILOT = ["inelastic-constitutive-discovery", "mendota-ice-phenology", "sparse-network-assimilation",
         "rv-astrometry-fitting", "spin-glass-groundstate", "symbolic-regression"]
VERIFIER_LIMITS = {"amr-poisson-optimize": 3600.0, "inelastic-constitutive-discovery": 120.0,
                   "inverse-lithography": 120.0, "masked-spherical-remap": 1800.0, "mendota-ice-phenology": 120.0,
                   "noisy-blackbox-optimization": 3600.0, "rv-astrometry-fitting": 360.0,
                   "sparse-network-assimilation": 120.0, "spin-glass-groundstate": 600.0,
                   "symbolic-regression": 600.0, "tess-transit-vetting": 1200.0, "traffic-flux-inversion": 1800.0}
GRADE = {"status": "graded", "correct": True, "reward": 1.0, "checks": {"passed": 5, "failed": 1},
         "pytest_outcomes": {"passed": 7}, "private_component_status": {"test_fit": "passed"},
         "verifier_tail": "7 passed in 3.1s", "exit": 0, "missing": []}
HEALTHY = {"running": True, "oom": 0, "oom_kill": 0}


def catalog():
    return [{"id": name, "prompt": f"Solve {name}.\n", "git_tree": "tree-" + name,
             "config": {"verifier": {"timeout_sec": limit}}} for name, limit in VERIFIER_LIMITS.items()]


class FakeBench:
    """Docker and the benchmark, remembered instead of run."""

    def __init__(self, *, ready=True, health=HEALTHY, grade=GRADE, failed_starts=0):
        self.is_ready, self.state, self.verdict, self.failed_starts = ready, health, grade, failed_starts
        self.started, self.stopped, self.copied, self.snapshots, self.graded = [], [], [], [], []

    def task(self, name):
        return next(row for row in catalog() if row["id"] == name)

    def ready(self, task):
        return self.is_ready

    def start(self, task):
        if self.failed_starts:
            self.failed_starts -= 1
            raise subprocess.CalledProcessError(125, ["docker", "run"], stderr="No such image: sha256:env")
        self.started.append(f"{len(self.started) + 1:064x}")
        return self.started[-1]

    def stop(self, container):
        self.stopped.append(container)

    def copy_skills(self, skills, container):
        self.copied.append((container, (skills / "sciskills-start-here" / "SKILL.md").is_file()))

    def health(self, container):
        return dict(self.state)

    def snapshot(self, container, cutoff):
        self.snapshots.append((container, cutoff))
        return "sha256:" + container

    def grade(self, task, snapshot):
        self.graded.append((task["id"], snapshot))
        if isinstance(self.verdict, Exception):
            raise self.verdict
        return dict(self.verdict)

    def images(self, task):
        return {"environment_image": "sha256:env", "tests_image": "sha256:tests"}


def fake_session(statuses=("completed",), **extra):
    """A stand-in for tbs_client.run_session; the nth launch ends with the nth status (the last one repeats)."""
    calls = []

    def session(model, folder, prompt, receipts, *, container, cap):
        calls.append({"model": model, "prompt": prompt, "container": container, "cap": cap,
                      "files": sorted(str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file())})
        receipts.mkdir(parents=True, exist_ok=True)
        status = statuses[min(len(calls), len(statuses)) - 1]
        return {"status": status, "seconds": 61.5, "cap_reached": status == "timeout", "reply": "done",
                "shell_calls": 4, "skills_loaded": [], "skill_scripts": [], "model": model, "model_id": "m",
                "provider": "claude", "model_identity": "provider_reported", "tool_sha256": "abc", "error": "limit",
                **extra}

    session.calls = calls
    return session


class PilotTest(unittest.TestCase):
    def test_selection_drops_side_services_then_takes_the_six_shortest_verifier_limits(self):
        self.assertEqual([task["id"] for task in tbs.pilot_tasks(catalog())], PILOT)
        self.assertEqual([task["id"] for task in tbs.pilot_tasks(list(reversed(catalog())))], PILOT)
        self.assertEqual(set(frontier.SIDECARS), {"inverse-lithography", "noisy-blackbox-optimization"})

    @unittest.skipUnless((frontier.SOURCE / ".git").exists(), "the benchmark source is not cached on this machine")
    def test_selection_on_the_cached_benchmark_source(self):
        self.assertEqual([task["id"] for task in tbs.pilot_tasks()], PILOT)

    def test_pilot_is_24_jobs_one_per_task_model_and_arm_under_the_hour_cap(self):
        jobs = tbs.pilot_jobs(tbs.pilot_tasks(catalog()), tbs.MODELS)
        self.assertEqual(len(jobs), 24)
        self.assertEqual({(j.task, j.model, j.arm) for j in jobs},
                         {(t, m, a) for t in PILOT for m in ("sonnet", "terra") for a in ("none", "skills2")})
        self.assertEqual({(j.stage, j.rep, j.cap) for j in jobs}, {("pilot", 1, 3600)})
        self.assertEqual((tbs.ARMS, tbs.MODELS, tbs.CAP), (("none", "skills2"), ("sonnet", "terra"), 3600))

    def test_smoke_is_one_task_under_both_models_and_arms_for_ten_minutes(self):
        jobs = tbs.smoke_jobs(tbs.pilot_tasks(catalog()), tbs.MODELS)
        self.assertEqual({(j.model, j.arm) for j in jobs},
                         {(m, a) for m in ("sonnet", "terra") for a in ("none", "skills2")})
        self.assertEqual({(j.stage, j.task, j.cap) for j in jobs}, {("smoke", PILOT[0], 600)})

    def test_receipts_path_and_controls_folder(self):
        job = tbs.Job("pilot", "symbolic-regression", "terra", "skills2", 1, 3600)
        self.assertEqual(job.path, Path("pilot/symbolic-regression/terra/skills2/r1"))
        self.assertEqual(tbs.OUT, tbs_client.native_client.REPO / "benchmark-runs/traps2/tbs")
        self.assertEqual(tbs.CONTROLS, tbs_client.native_client.REPO / "benchmark-runs/traps2/tbs-controls")

    def test_frontier_reads_its_control_receipts_from_the_folder_this_module_names(self):
        self.assertEqual(frontier.STATE, Path(os.environ["SCISKILLS_TBS_STATE"]))
        check = ("from benchmarks.traps2 import tbs; from benchmarks.research_review import frontier; "
                 "raise SystemExit(frontier.STATE != tbs.CONTROLS)")
        clean = {key: value for key, value in os.environ.items() if key != "SCISKILLS_TBS_STATE"}
        self.assertEqual(subprocess.run([sys.executable, "-c", check], cwd=tbs.REPO, env=clean).returncode, 0)


class ExecuteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "receipts"
        self.job = tbs.Job("pilot", "symbolic-regression", "sonnet", "none", 1, 3600)
        self.pauses = []

    def tearDown(self):
        self.tmp.cleanup()

    def run_job(self, job, session, bench):
        return tbs.execute(job, self.out, session=session, authenticate=lambda: {"plan": "max"},
                           pause=self.pauses.append, bench=bench)

    def saved(self, job=None):
        return json.loads((self.out / (job or self.job).path / "record.json").read_text())

    def test_grades_a_snapshot_saves_and_resumes(self):
        bench, session = FakeBench(), fake_session()
        record = self.run_job(self.job, session, bench)
        container = bench.started[0]
        self.assertEqual(bench.snapshots, [(container, False)])
        self.assertEqual(bench.graded, [("symbolic-regression", "sha256:" + container)])
        self.assertEqual(bench.stopped, [container])
        for key in ("correct", "reward", "checks", "pytest_outcomes", "private_component_status", "verifier_tail"):
            self.assertEqual(record["grade"][key], GRADE[key])
        self.assertEqual(record, self.saved())
        again = self.run_job(self.job, fake_session(), bench)
        self.assertEqual(again, record)
        self.assertEqual((len(session.calls), len(bench.started), len(bench.graded)), (1, 1, 1))

    def test_record_holds_the_job_the_session_and_the_provenance(self):
        record = self.run_job(self.job, fake_session(), FakeBench())
        expected = {"stage": "pilot", "task": "symbolic-regression", "model": "sonnet", "arm": "none", "rep": 1,
                    "cap": 3600, "path": str(self.job.path), "status": "completed", "seconds": 61.5,
                    "cap_reached": False, "reply": "done", "shell_calls": 4, "skills_loaded": [],
                    "skill_scripts": [], "model_id": "m", "model_identity": "provider_reported", "attempts": 1,
                    "auth": {"plan": "max"}, "manifest_commit": frontier.MANIFEST["commit"],
                    "task_git_tree": "tree-symbolic-regression", "tool_sha256": "abc",
                    "images": {"environment_image": "sha256:env", "tests_image": "sha256:tests"},
                    "snapshot": "sha256:" + f"{1:064x}", "container": HEALTHY}
        self.assertEqual({key: record[key] for key in expected}, expected)
        self.assertEqual(len(record["prompt_sha256"]), 64)

    def test_arms_differ_only_in_what_the_folder_and_the_container_hold(self):
        bench, session = FakeBench(), fake_session()
        self.run_job(self.job, session, bench)
        self.run_job(tbs.Job("pilot", "symbolic-regression", "sonnet", "skills2", 1, 3600), session, bench)
        plain, skilled = session.calls
        self.assertEqual(plain["prompt"], "Solve symbolic-regression.\n\n" + tbs_client.HARNESS.format(minutes=60))
        self.assertEqual((plain["container"], plain["cap"], plain["model"]), (bench.started[0], 3600, "sonnet"))
        self.assertEqual((skilled["prompt"], skilled["cap"], skilled["model"]), (plain["prompt"], 3600, "sonnet"))
        self.assertEqual(plain["files"], [])
        self.assertIn("CLAUDE.md", skilled["files"])
        self.assertIn(".claude/skills/sciskills-start-here/SKILL.md", skilled["files"])
        self.assertEqual(bench.copied, [(skilled["container"], True)])

    def test_container_is_stopped_even_when_the_session_raises(self):
        bench = FakeBench()

        def broken(model, folder, prompt, receipts, **_):
            raise OSError("the client could not start")

        with self.assertRaises(OSError):
            self.run_job(self.job, broken, bench)
        self.assertEqual(bench.stopped, bench.started)
        self.assertEqual(len(bench.started), 1)
        self.assertFalse((self.out / self.job.path / "record.json").exists())

    def test_quota_is_not_saved_and_raises(self):
        bench = FakeBench()
        with self.assertRaises(QuotaExhausted):
            self.run_job(self.job, fake_session(("quota_exhausted",)), bench)
        self.assertFalse((self.out / self.job.path / "record.json").exists())
        self.assertEqual((bench.stopped, bench.snapshots, bench.graded), (bench.started, [], []))

    def test_retryable_status_is_retried_in_a_new_container_and_never_scored(self):
        bench, session = FakeBench(), fake_session(("cli_error", "completed"))
        record = self.run_job(self.job, session, bench)
        first, second = bench.started
        self.assertNotEqual(first, second)
        self.assertEqual([call["container"] for call in session.calls], [first, second])
        self.assertEqual(bench.stopped, [first, second])
        self.assertEqual(bench.snapshots, [(second, False)])
        self.assertEqual((record["status"], record["attempts"], record["grade"]["correct"]), ("completed", 2, True))
        self.assertEqual(self.pauses, [BACKOFF_SECONDS])
        self.assertTrue((self.out / self.job.path / "attempt-2").is_dir())

    def test_killed_container_is_retried_then_left_unscored_and_run_again_next_time(self):
        bench, session = FakeBench(health={**HEALTHY, "running": False}), fake_session()
        record = self.run_job(self.job, session, bench)
        self.assertEqual((record["status"], record["attempts"]), ("container_killed", MAX_ATTEMPTS))
        self.assertEqual((record["snapshot"], record["grade"]), (None, {}))
        self.assertEqual((len(bench.started), bench.stopped, bench.graded), (MAX_ATTEMPTS, bench.started, []))
        healthy = FakeBench()
        self.assertEqual(self.run_job(self.job, session, healthy)["grade"]["correct"], True)
        self.assertEqual(len(session.calls), MAX_ATTEMPTS + 1)

    def test_memory_kill_is_infrastructure_only_when_the_engine_not_the_task_limit_caused_it(self):
        starved = {"running": True, "oom": 0, "oom_kill": 1}  # killed with the task's own limit never reached
        record = self.run_job(self.job, fake_session(), FakeBench(health=starved))
        self.assertEqual((record["status"], record["snapshot"], record["container"]),
                         ("container_killed", None, starved))
        over = {"running": True, "oom": 2, "oom_kill": 2}  # the session's own work outgrew the task's limit
        other = tbs.Job("pilot", "mendota-ice-phenology", "sonnet", "none", 1, 3600)
        scored = self.run_job(other, fake_session(), FakeBench(health=over))
        self.assertEqual((scored["status"], scored["grade"]["correct"], scored["container"]),
                         ("completed", True, over))

    def test_container_that_will_not_start_is_tried_again_and_left_unscored_if_it_never_does(self):
        bench, session = FakeBench(failed_starts=1), fake_session()
        record = self.run_job(self.job, session, bench)
        self.assertEqual((record["status"], record["attempts"], len(session.calls)), ("completed", 2, 1))
        self.assertEqual(self.pauses, [BACKOFF_SECONDS])
        other = tbs.Job("pilot", "mendota-ice-phenology", "sonnet", "none", 1, 3600)
        never = self.run_job(other, session, FakeBench(failed_starts=MAX_ATTEMPTS))
        self.assertEqual((never["status"], never["snapshot"], never["grade"]), ("container_unavailable", None, {}))
        self.assertIn("No such image", never["error"])
        self.assertEqual(len(session.calls), 1)

    def test_network_error_that_outlasts_the_retries_stops_the_wave_unsaved(self):
        bench = FakeBench()
        with self.assertRaises(NetworkDown):
            self.run_job(self.job, fake_session(("network_error",)), bench)
        self.assertEqual(len(bench.started), MAX_ATTEMPTS)
        self.assertFalse((self.out / self.job.path / "record.json").exists())

    def test_session_cut_at_the_cap_is_scored_from_the_cutoff_snapshot(self):
        bench = FakeBench(grade={**GRADE, "correct": False, "reward": 0.0})
        record = self.run_job(self.job, fake_session(("timeout",)), bench)
        self.assertEqual(bench.snapshots, [(bench.started[0], True)])
        self.assertEqual((record["status"], record["cap_reached"], record["grade"]["correct"]),
                         ("timeout", True, False))

    def test_missing_controls_fail_loudly_before_any_container_or_session(self):
        bench, session = FakeBench(ready=False), fake_session()
        with self.assertRaisesRegex(RuntimeError, "control"):
            self.run_job(self.job, session, bench)
        self.assertEqual((bench.started, session.calls), ([], []))

    def test_verifier_failure_keeps_the_session_and_only_grading_is_repeated(self):
        session = fake_session()
        with self.assertRaises(RuntimeError):
            self.run_job(self.job, session, FakeBench(grade=RuntimeError("docker is not answering")))
        kept = self.saved()
        self.assertEqual((kept["status"], kept["grade"], kept["snapshot"]), ("completed", {}, "sha256:" + f"{1:064x}"))
        unscored = FakeBench(grade={"status": "verifier_killed", "correct": None, "reward": None})
        self.assertIsNone(self.run_job(self.job, session, unscored)["grade"]["correct"])
        bench = FakeBench()
        record = self.run_job(self.job, session, bench)
        self.assertEqual((record["grade"]["correct"], self.saved()["grade"]["reward"]), (True, 1.0))
        self.assertEqual((len(session.calls), bench.started, bench.graded),
                         (1, [], [("symbolic-regression", kept["snapshot"])]))


class BenchTest(unittest.TestCase):
    def health(self, running, events):
        answers = [mock.Mock(returncode=0, stdout=running), mock.Mock(returncode=0, stdout=events)]
        with mock.patch.object(frontier, "_docker", return_value=["docker"]), \
                mock.patch.object(frontier, "command", return_value=answers[0]) as inspected, \
                mock.patch.object(frontier, "_root_exec", return_value=answers[1]) as read:
            found = tbs.Bench().health("c1")
        self.assertEqual(inspected.call_args.args, ("docker", "inspect", "-f", "{{.State.Running}}", "c1"))
        self.assertEqual(read.call_args.args, ("c1", "cat", "/sys/fs/cgroup/memory.events"))
        return found

    def test_health_reads_whether_the_container_runs_and_its_memory_kills(self):
        events = "low 0\nhigh 0\nmax 31\noom 2\noom_kill 3\noom_group_kill 0\n"
        self.assertEqual(self.health("true\n", events), {"running": True, "oom": 2, "oom_kill": 3})
        self.assertEqual(self.health("false\n", ""), {"running": False, "oom": 0, "oom_kill": 0})

    def test_cutoff_snapshot_commits_the_paused_container_and_an_ordinary_one_does_not(self):
        with mock.patch.object(container_tool, "freeze_snapshot", return_value="sha256:cut") as frozen, \
                mock.patch.object(frontier, "snapshot", return_value="sha256:end") as plain:
            self.assertEqual(tbs.Bench().snapshot("c1", True), "sha256:cut")
            self.assertEqual(tbs.Bench().snapshot("c2", False), "sha256:end")
        self.assertEqual(frozen.call_args.args[0], "c1")
        self.assertIsNone(frozen.call_args.args[1]())
        plain.assert_called_once_with("c2")

    def test_skills_are_copied_into_the_container_and_made_readable_by_anyone(self):
        ran = []
        with mock.patch.object(frontier, "_docker", return_value=["docker", "--context", "x"]), \
                mock.patch.object(frontier, "command", side_effect=lambda *args, **kw: ran.append(args)), \
                mock.patch.object(frontier, "_root_exec", side_effect=lambda *args, **kw: ran.append(args)):
            tbs.Bench().copy_skills(Path("/s/.claude/skills"), "c1")
        self.assertEqual(ran, [("c1", "mkdir", "-p", "/opt/sciskills/skills"),
                               ("docker", "--context", "x", "cp", "/s/.claude/skills/.", "c1:/opt/sciskills/skills"),
                               ("c1", "chmod", "-R", "a+rX", "/opt/sciskills")])


def finished(job, correct=True):
    return {"path": str(job.path), "status": "completed", "seconds": 1.0, "shell_calls": 2, "skills_loaded": [],
            "grade": {"correct": correct, "checks": {"passed": 3}}}


class WaveTest(unittest.TestCase):
    def jobs(self, count=3):
        return [tbs.Job("pilot", f"task-{n}", model, arm, 1, 3600)
                for n in range(count) for model in tbs.MODELS for arm in tbs.ARMS]

    def test_quota_stop_ends_one_provider_and_reports_it(self):
        said, ran = [], []

        def runner(job, out):
            ran.append(job.model)
            if job.model == "terra":
                raise QuotaExhausted("terra: limit")
            return finished(job)

        code = tbs.run_wave(self.jobs(), Path("unused"), workers=2, runner=runner, report=said.append)
        self.assertEqual(code, 2)
        self.assertEqual((ran.count("terra"), ran.count("sonnet")), (1, 6))
        self.assertEqual(len([line for line in said if line.startswith("STOPPED codex")]), 1)
        self.assertEqual(len([line for line in said if line.startswith("[")]), 6)

    def test_broken_job_is_reported_and_the_rest_still_run(self):
        said = []

        def runner(job, out):
            if job.task == "task-0":
                raise RuntimeError("no valid control receipt")
            return finished(job)

        self.assertEqual(tbs.run_wave(self.jobs(2), Path("unused"), workers=2, runner=runner, report=said.append), 0)
        self.assertEqual(len([line for line in said if line.startswith("UNSCORED")]), 4)
        self.assertEqual(len([line for line in said if line.startswith("[")]), 4)

    def peak(self, workers):
        lock, running, peaks = threading.Lock(), [], {"all": 0, "sonnet": 0, "terra": 0}

        def runner(job, out):
            with lock:
                running.append(job.model)
                peaks["all"] = max(peaks["all"], len(running))
                peaks[job.model] = max(peaks[job.model], running.count(job.model))
            time.sleep(0.01)
            with lock:
                running.remove(job.model)
            return finished(job)

        tbs.run_wave(self.jobs(), Path("unused"), workers=workers, runner=runner, report=lambda line: None)
        return peaks

    def test_two_jobs_of_one_model_never_run_together(self):
        for workers in (2, 4):
            peaks = self.peak(workers)
            self.assertEqual((peaks["sonnet"], peaks["terra"]), (1, 1))
            self.assertLessEqual(peaks["all"], 2)
        self.assertEqual(self.peak(1)["all"], 1)
        self.assertEqual(tbs.WORKERS, 2)

    def test_the_two_models_run_side_by_side(self):
        meeting, lock, met, said = threading.Barrier(2, timeout=5), threading.Lock(), set(), []

        def runner(job, out):
            with lock:
                first = job.model not in met
                met.add(job.model)
            if first:
                meeting.wait()  # breaks, and the job goes unscored, unless the other model is running too
            return finished(job)

        tbs.run_wave(self.jobs(), Path("unused"), workers=2, runner=runner, report=said.append)
        self.assertEqual([line for line in said if line.startswith("UNSCORED")], [])


class ControlsTest(unittest.TestCase):
    def test_copies_the_pilot_receipts_and_their_context_copies_and_leaves_the_source_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, target = Path(tmp) / "source", Path(tmp) / "target"
            names = ["symbolic-regression.json", "contexts/fe9c/symbolic-regression.json",
                     "contexts/60f2/symbolic-regression.json", "mendota-ice-phenology.json",
                     "inverse-lithography.json", "contexts/fe9c/inverse-lithography.json", "history/old.json"]
            for name in names:
                (source / name).parent.mkdir(parents=True, exist_ok=True)
                (source / name).write_text(json.dumps({"from": name}))
            before = {path: path.stat().st_mtime_ns for path in source.rglob("*")}
            copied = tbs.copy_controls(source, target, ["symbolic-regression", "mendota-ice-phenology", "absent"])
            found = sorted(str(path.relative_to(target)) for path in target.rglob("*.json"))
            self.assertEqual(found, sorted(names[:4]))
            self.assertEqual(sorted(copied), sorted(target / name for name in names[:4]))
            self.assertEqual(json.loads((target / names[1]).read_text()), {"from": names[1]})
            self.assertEqual({path: path.stat().st_mtime_ns for path in source.rglob("*")}, before)
            with self.assertRaises(ValueError):
                tbs.copy_controls(source, source, ["symbolic-regression"])


class ReportTest(unittest.TestCase):
    def records(self):
        base = {"stage": "pilot", "task": "symbolic-regression", "rep": 1, "seconds": 3600.4, "shell_calls": 41}
        return [
            {**base, "model": "terra", "arm": "skills2", "status": "timeout", "cap_reached": True,
             "skills_loaded": ["sciskills-start-here", "stats-sanity"],
             "grade": {"correct": True, "checks": {"passed": 6}}},
            {**base, "model": "sonnet", "arm": "none", "status": "completed", "cap_reached": False,
             "skills_loaded": [], "seconds": 912.0,
             "grade": {"correct": False, "pytest_outcomes": {"passed": 2, "failed": 5}}},
            {**base, "model": "sonnet", "arm": "skills2", "status": "cli_error", "cap_reached": False,
             "skills_loaded": [], "grade": {}},
            {**base, "model": "terra", "arm": "none", "status": "completed", "cap_reached": False,
             "skills_loaded": [], "grade": {"status": "verifier_killed", "correct": None}},
        ]

    def test_report_is_a_markdown_table_with_a_row_per_job(self):
        table = tbs.render(self.records()).splitlines()
        self.assertEqual(table[0], "| task | model | arm | result | checks | seconds | cap reached | shell calls "
                                   "| skills loaded |")
        self.assertEqual(table[1], "|---|---|---|---|---|---|---|---|---|")
        self.assertEqual(table[2:], [
            "| symbolic-regression | sonnet | none | fail | 2/7 | 912.0 | no | 41 | - |",
            "| symbolic-regression | sonnet | skills2 | unscored (cli_error) | - | 3600.4 | no | 41 | - |",
            "| symbolic-regression | terra | none | unscored (verifier_killed) | - | 3600.4 | no | 41 | - |",
            "| symbolic-regression | terra | skills2 | pass | 6/6 | 3600.4 | yes | 41 "
            "| sciskills-start-here, stats-sanity |"])

    def test_report_command_reads_saved_records_of_the_stage(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            for row in self.records():
                tbs.save(out / "pilot" / row["task"] / row["model"] / row["arm"] / "r1" / "record.json", row)
            tbs.save(out / "smoke" / "x" / "sonnet" / "none" / "r1" / "record.json",
                     {**self.records()[0], "stage": "smoke", "task": "smoke-only"})
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed):
                self.assertEqual(tbs.main(["report", "--out", str(out)]), 0)
        self.assertEqual(printed.getvalue(), tbs.render(self.records()))
        self.assertNotIn("smoke-only", printed.getvalue())

    def test_unknown_model_is_refused_before_anything_runs(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            tbs.main(["pilot", "--models", "sonnet,gpt"])


if __name__ == "__main__":
    unittest.main()
