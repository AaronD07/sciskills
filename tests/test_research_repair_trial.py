"""Regressions for the frozen scientific repair comparison."""

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from benchmarks.research_review import container_tool, frontier, repair_trial, study


class RepairTrialTests(unittest.TestCase):
    def test_same_totals_can_hide_opposing_repairs_and_regressions(self):
        names = [
            "private original defect A",
            "private original defect B",
            "private working C",
            "private working D",
            "private skipped E",
        ]
        states = {
            "draft": ["failed", "failed", "passed", "passed", "passed"],
            "ordinary": ["passed", "failed", "failed", "passed", "skipped"],
            "repair": ["failed", "passed", "passed", "failed", "passed"],
        }
        statuses = {
            a: frontier._component_status(
                [{"name": n, "status": v} for n, v in zip(names, seq)]
            )
            for a, seq in states.items()
        }
        counts = repair_trial.matched_components(statuses)
        self.assertEqual(
            counts,
            {
                "comparable": 4,
                "other": 1,
                "both_fixed": 0,
                "both_broke": 0,
                "ordinary_only_fixed": 1,
                "skill_only_fixed": 1,
                "ordinary_only_broke": 1,
                "skill_only_broke": 1,
            },
        )
        self.assertNotIn("private", json.dumps(counts))
        del statuses["repair"][names[0]]
        self.assertIsNone(repair_trial.matched_components(statuses))
        self.assertEqual(
            frontier._component_status([{"name": "duplicate", "status": "passed"}] * 2),
            {},
        )
        self.assertIsNone(repair_trial.matched_components({}))

    def test_effort_totals_require_both_reviews_and_a_scored_first_draft(self):
        rows = []
        for task in ("complete", "missing_time", "missing_grade", "zero", "invalid"):
            rows.append(
                {
                    "task": task,
                    "model": "terra",
                    "arms": {a: {"correct": False} for a in repair_trial.ARMS},
                    "review_effort": {
                        a: {"elapsed_seconds": 2.25, "tool_calls": 1}
                        for a in ("ordinary", "repair")
                    },
                }
            )
        rows[0]["review_effort"]["repair"].update(elapsed_seconds=4.50, tool_calls=3)
        del rows[1]["review_effort"]["repair"]["elapsed_seconds"]
        del rows[2]["arms"]["draft"]["correct"]
        for arm in ("ordinary", "repair"):
            rows[3]["review_effort"][arm].update(elapsed_seconds=0, tool_calls=0)
        rows[4]["review_effort"]["ordinary"]["tool_calls"] = True
        table = "\n".join(repair_trial.review_effort_table(rows, 4))
        self.assertIn("2 of 4 complete comparisons", table)
        self.assertIn("| **Total** | 2.25 | 4.50 | 1 | 3 |", table)
        self.assertIn("zero (terra)", table)
        self.assertNotIn("missing_", table)
        self.assertNotIn("invalid (terra)", table)
        self.assertEqual(repair_trial.review_effort_table(rows[1:3], 1), [])

    def test_effort_excludes_malformed_and_reconstructed_session_receipts(self):
        session = {"elapsed_seconds": 2, "calls": []}
        self.assertEqual(
            repair_trial.session_effort({"session": session})["tool_calls"], 0
        )
        self.assertIsNone(
            repair_trial.session_effort(
                {"session": session, "recovery": {"method": "replay"}}
            )
        )
        for call in (
            None,
            {"code": "private"},
            {"code": "x", "status": True, "output": ""},
        ):
            self.assertIsNone(
                repair_trial.session_effort({"session": {**session, "calls": [call]}})
            )

    def test_two_models_on_one_task_count_once_and_regressions_reduce_net(self):
        protocol = study.read(repair_trial.PROTOCOL)
        archive = {
            "protocol_sha256": study.digest(repair_trial.PROTOCOL.read_text()),
            "skill_sha256": protocol["skill_sha256"],
            "observations": [],
        }
        for task in protocol["tasks"]:
            for model in protocol["models"]:
                archive["observations"].append(
                    {
                        "task": task,
                        "model": model,
                        "arms": {
                            a: {
                                "outcome": "graded",
                                "correct": False,
                                "reward": 0,
                                "draft_sha256": study.digest(task + model),
                            }
                            for a in repair_trial.ARMS
                        },
                    }
                )
        rows = archive["observations"]

        def passes(i, *arms):
            for arm in arms:
                rows[i]["arms"][arm].update(correct=True, reward=1)

        passes(0, "repair")
        passes(1, "repair")
        self.assertEqual(repair_trial.summarize(archive, protocol)["target"], "missed")
        passes(2, "repair")
        passes(3, "draft", "ordinary")
        result = repair_trial.summarize(archive, protocol)
        self.assertEqual(
            (result["target"], result["net"], result["distinct"]), ("met", 2, 2)
        )
        self.assertEqual(result["ordinary_only"], result["broken_drafts"])
        rows[0]["arms"]["ordinary"]["draft_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "fingerprints"):
            repair_trial.summarize(archive, protocol)
        rows[0]["arms"]["ordinary"]["draft_sha256"] = rows[0]["arms"]["draft"][
            "draft_sha256"
        ]
        rows[-1]["arms"]["draft"] = {
            "outcome": "ungraded",
            "reason": "verifier_timeout",
        }
        rows[0]["arms"]["ordinary"]["pytest_outcomes"] = {"passed": 4, "failed": 5}
        self.assertEqual(repair_trial.summarize(archive, protocol)["target"], "pending")
        rendered = repair_trial.render(archive)
        self.assertIn("4 passed", rendered)
        self.assertIn("verifier timeout", rendered)
        with self.assertRaises(ValueError):
            repair_trial.summarize(
                {**archive, "observations": [*rows[:-1], rows[0]]}, protocol
            )

    def test_audited_timeouts_explain_missing_pairs_without_scoring_them(self):
        protocol = study.read(repair_trial.PROTOCOL)
        closed = study.read(repair_trial.REFERENCE_TIMEOUTS)
        rows = []
        for task in protocol["tasks"]:
            for model in protocol["models"]:
                arm = (
                    {"outcome": "missing", "reason": "no_qualified_control"}
                    if task in closed
                    else {
                        "outcome": "graded",
                        "correct": False,
                        "reward": 0,
                        "draft_sha256": study.digest(task + model),
                    }
                )
                rows.append(
                    {
                        "task": task,
                        "model": model,
                        "arms": {a: arm.copy() for a in repair_trial.ARMS},
                    }
                )
        archive = {
            "protocol_sha256": study.digest(repair_trial.PROTOCOL.read_text()),
            "skill_sha256": protocol["skill_sha256"],
            "observations": rows,
        }
        self.assertEqual(repair_trial.summarize(archive, protocol)["target"], "pending")
        archive["closed_references"] = closed
        summary = repair_trial.summarize(archive, protocol)
        self.assertEqual(
            (summary["matched"], len(summary["ungradable"]), summary["target"]),
            (20, 4, "inconclusive"),
        )
        next(r for r in rows if r["task"] not in closed)["arms"]["repair"] = {
            "outcome": "missing"
        }
        self.assertEqual(repair_trial.summarize(archive, protocol)["target"], "pending")
        with self.assertRaisesRegex(ValueError, "Unrecognized"):
            repair_trial.summarize(
                {**archive, "closed_references": {next(iter(closed)): {}}}, protocol
            )
        next(r for r in rows if r["task"] in closed)["arms"]["draft"] = {
            "outcome": "awaiting grade"
        }
        with self.assertRaisesRegex(ValueError, "conflicts"):
            repair_trial.summarize(archive, protocol)

    def test_reference_closure_requires_the_audited_private_receipts(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            task = "example"
            receipt = {
                "participant_context": "engine",
                "status": "unqualified_reference_solution",
            }
            expected = {task: {"engine": study.digest(study.encode(receipt))}}
            manifest = root / "reference-timeouts.json"
            study.save(manifest, expected)
            path = root / "frontier-controls/contexts/machine/example.json"
            missing = {"outcome": "missing", "reason": "no_qualified_control"}
            rows = [
                {
                    "task": task,
                    "model": "terra",
                    "arms": {a: missing for a in repair_trial.ARMS},
                }
            ]
            with patch.object(repair_trial, "REFERENCE_TIMEOUTS", manifest):
                self.assertEqual(repair_trial.closed_references(root, rows), {})
                study.save(path, receipt)
                self.assertEqual(repair_trial.closed_references(root, rows), expected)
                extra = path.parent.parent / "legacy" / path.name
                study.save(extra, {})
                self.assertEqual(repair_trial.closed_references(root, rows), {})
                extra.unlink()
                attempt = study.row_path(
                    root, "frontier", "holdout", {"id": task}, "terra", "draft"
                ).with_suffix(".attempt")
                study.save(attempt, {})
                self.assertEqual(repair_trial.closed_references(root, rows), {})
                attempt.unlink()
                study.save(path, {**receipt, "status": "verified"})
                self.assertEqual(repair_trial.closed_references(root, rows), {})
                study.save(path, receipt)
                study.save(
                    study.row_path(
                        root, "frontier", "holdout", {"id": task}, "terra", "draft"
                    ),
                    {},
                )
                self.assertEqual(repair_trial.closed_references(root, rows), {})

    def test_unplaced_assignment_reports_only_observed_control_status(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            receipt = root / "frontier-controls" / "test-case.json"
            receipt.parent.mkdir()

            def check(expected):
                arms = repair_trial.assignment(root, "test-case", "terra", {})
                self.assertEqual(arms, {arm: expected for arm in repair_trial.ARMS})

            missing = {"outcome": "missing"}
            check(missing)
            study.save(receipt, {})
            check(missing)
            control = {
                "task": "test-case",
                "phase": "holdout",
                "commit": frontier.MANIFEST["commit"],
                "negative": {"correct": False},
                "ready": False,
            }
            study.save(receipt, control)
            check({**missing, "reason": "no_qualified_control"})
            study.save(receipt, {**control, "phase": "dev"})
            check(missing)
            study.save(
                receipt,
                {**control, "ready": True, "positive": {"correct": True, "reward": 1}},
            )
            check(missing)

    def test_unresolved_attempt_never_resamples_after_supervisor_loss(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = (root, "frontier", "holdout", {"id": "case"}, "terra", "draft", {})
            with (
                patch.object(study, "module"),
                patch.object(
                    study,
                    "grade_and_run",
                    side_effect=RuntimeError("supervisor exited"),
                ) as launch,
            ):
                with self.assertRaisesRegex(RuntimeError, "supervisor exited"):
                    study.run_one(args)
                with self.assertRaisesRegex(
                    RuntimeError, "Unresolved original attempt"
                ):
                    study.run_one(args)
                self.assertEqual(launch.call_count, 1)

    def test_known_prelaunch_error_retries_without_resampling_a_model(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = (
                root,
                "frontier",
                "holdout",
                {"id": "case", "prompt": "example"},
                "terra",
                "draft",
                {},
            )
            with (
                patch.object(study, "module"),
                patch.object(
                    study,
                    "participant_engine",
                    side_effect=RuntimeError("preflight failed"),
                ) as check,
            ):
                for _ in range(2):
                    with self.assertRaisesRegex(RuntimeError, "preflight failed"):
                        study.run_one(args)
                self.assertEqual(check.call_count, 2)

    def test_recovering_a_legacy_session_never_issues_prelaunch_proof(self):
        with TemporaryDirectory() as tmp:
            scratch = Path(tmp) / "example.terra.draft-123"
            scratch.mkdir()
            (scratch / "stdout").write_text("original session")
            with (
                patch.object(study, "module"),
                patch.object(
                    study, "participant_engine", side_effect=RuntimeError("lost engine")
                ),
            ):
                with self.assertRaisesRegex(RuntimeError, "lost engine"):
                    study.grade_and_run(
                        Path(tmp),
                        "frontier",
                        "holdout",
                        {"id": "example", "prompt": "task"},
                        "terra",
                        "draft",
                        {},
                        scratch,
                    )
            self.assertFalse(
                scratch.with_suffix(scratch.suffix + ".unstarted").exists()
            )

    def test_full_assignment_rejects_invalid_receipts(self):
        protocol = {"skill_sha256": "frozen"}
        task = "example"

        def path(root, arm):
            return study.row_path(
                root, "frontier", "holdout", {"id": task}, "terra", arm
            )

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            study.save(
                root / "frontier" / "execution-contexts" / "example.json",
                {"context": "participant", "engine": "engine"},
            )
            study.save(
                root / "frontier-controls" / "example.json",
                {
                    "task": task,
                    "phase": "holdout",
                    "participant_context": "participant",
                    "participant_engine": "engine",
                    "verifier_context": "verifier",
                    "verifier_engine": "second",
                    "ready": True,
                    "positive": {"correct": True, "reward": 1},
                    "negative": {"correct": False},
                },
            )
            draft = {
                "track": "frontier",
                "phase": "holdout",
                "task": task,
                "model": "terra",
                "arm": "draft",
                "status": "submitted",
                "participant_context": "participant",
                "participant_engine": "engine",
                "image": "sha256:" + "a" * 64,
                "score": {"status": "graded", "correct": False, "reward": 0},
                "session": {
                    "model": "gpt-6.1-terra",
                    "reply": "draft",
                    "calls": [],
                    "subscription": {
                        "auth": {
                            "claude_api_provider": "firstParty",
                            "claude_extra_usage": False,
                            "codex": "ChatGPT",
                            "codex_included_usage_available": True,
                        }
                    },
                },
            }
            study.save(path(root, "draft"), draft)
            history = {
                "PRIOR_WORK.json": study.digest(study.encode([])),
                "PRIOR_REPLY.txt": study.digest("draft"),
            }
            review = {
                **draft,
                "parent_scheme": "participant-v1",
                "parent": study.draft_identity(draft),
                "session": {
                    **draft["session"],
                    "review_context_sha256": history,
                    "elapsed_seconds": 60.25,
                    "calls": [
                        {
                            "code": "private code",
                            "output": "private output",
                            "status": 0,
                        }
                    ],
                },
                "score": {"status": "graded", "correct": True, "reward": 1},
            }
            for arm in ("ordinary", "repair"):
                study.save(
                    path(root, arm),
                    {**review, "arm": arm, "review_skill_sha256": "frozen"},
                )

            def result():
                return repair_trial.assignment(root, task, "terra", protocol)

            self.assertEqual(
                [result()[arm]["correct"] for arm in repair_trial.ARMS],
                [False, True, True],
            )
            with patch.object(study, "read", wraps=study.read) as read:
                triplet = repair_trial.observation(root, task, "terra", protocol)
                self.assertIsNone(triplet["component_transitions"])
                for arm in ("ordinary", "repair"):
                    self.assertEqual(triplet["review_effort"][arm]["tool_calls"], 1)
                    self.assertEqual(
                        triplet["review_effort"][arm]["elapsed_seconds"], 60.25
                    )
                self.assertNotIn("private code", str(triplet))
                self.assertNotIn("private output", str(triplet))
                for arm in repair_trial.ARMS:
                    self.assertEqual(
                        sum(
                            call.args == (path(root, arm),)
                            for call in read.call_args_list
                        ),
                        1,
                    )
            self.assertEqual(triplet["arms"], result())
            original = study.read(path(root, "repair"))
            for changes, expected in [
                ({"participant_engine": "different"}, "unverified_engine"),
                ({"review_skill_sha256": "different"}, "unverified_skill"),
                ({"parent": "other draft"}, "lineage_error"),
                (
                    {"session": {**review["session"], "review_context_sha256": {}}},
                    "unverified_review_history",
                ),
                (
                    {"session": {**review["session"], "subscription": {}}},
                    "unverified_subscription",
                ),
                (
                    {"session": {**review["session"], "reported_model": "different"}},
                    "unverified_model",
                ),
                (
                    {
                        "session": {
                            **review["session"],
                            "client_deadline_reached": True,
                            "cutoff_image": "other",
                        }
                    },
                    "unverified_deadline",
                ),
                ({"score": {"correct": True, "reward": 0.98}}, "unverified_reward"),
                ({"image": None}, "unverified_snapshot"),
            ]:
                with self.subTest(outcome=expected):
                    study.save(path(root, "repair"), {**original, **changes})
                    self.assertEqual(result()["repair"]["outcome"], expected)

    def test_one_unavailable_task_does_not_starve_others(self):
        protocol = {"tasks": {"unavailable": 1, "ready": 2}, "models": ["terra"]}
        calls = []
        with (
            TemporaryDirectory() as tmp,
            (
                patch.object(
                    repair_trial,
                    "validate_protocol",
                    return_value=(protocol, "text", {"ready": {"id": "ready"}}),
                )
            ),
            patch.object(
                repair_trial.dispatch,
                "reserve_context",
                side_effect=[ValueError("no controls"), {"context": "ctx"}],
            ),
            patch.object(study, "run_one", side_effect=lambda job: calls.append(job)),
            patch.object(
                repair_trial,
                "assignment",
                return_value={a: {"correct": False} for a in repair_trial.ARMS},
            ),
            redirect_stdout(io.StringIO()),
        ):
            blocked = repair_trial.run(Path(tmp), list(protocol["tasks"]), ["terra"])
        self.assertEqual(len(blocked), 1)
        self.assertEqual({job[5] for job in calls}, set(repair_trial.ARMS))

    def test_tool_respects_remaining_session_budget(self):
        msg = {
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "shell",
                "arguments": {"command": "true", "timeout_seconds": 120},
            },
        }
        with (
            TemporaryDirectory() as tmp,
            patch.object(
                container_tool, "validate_container", return_value="/workspace"
            ),
            patch.object(container_tool.sys, "stdin", [json.dumps(msg)] * 2),
            patch.object(container_tool.time, "monotonic", side_effect=[99.1, 102.0]),
            patch.object(container_tool, "shell", return_value=(0, "ok")) as shell,
            redirect_stdout(io.StringIO()),
        ):
            out = Path(tmp) / "calls"
            container_tool.serve("container", out, 120, 102.0)
            self.assertEqual(
                [json.loads(line)["status"] for line in out.read_text().splitlines()],
                [0, 124],
            )
            shell.assert_called_once_with("container", "true", 2)

    def test_cutoff_commit_is_taken_while_container_is_paused(self):
        calls = []

        def run(args, **kwargs):
            calls.append(args[1])

        def commit(args, **kwargs):
            calls.append(args[1])
            return "sha256:" + "1" * 64

        with (
            patch.object(container_tool.subprocess, "run", side_effect=run),
            patch.object(container_tool.subprocess, "check_output", side_effect=commit),
        ):
            self.assertEqual(
                container_tool.freeze_snapshot(
                    "cid", lambda: calls.append("stop_client")
                ),
                "sha256:" + "1" * 64,
            )
        self.assertEqual(calls, ["pause", "stop_client", "commit", "unpause"])
