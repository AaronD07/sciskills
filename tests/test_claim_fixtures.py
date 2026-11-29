import csv
import json
import math
import os
from pathlib import Path
import random
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from benchmarks.targeted.claim_fixtures import (
    FILES, REPO, _common_growth_definitions, _hidden_cohort, _ordinary_leakage_accuracy, collect_grade,
    grade_leakage, stage_task,
)
from benchmarks.understanding.claim_oracles import (
    assay_reference, grade_assay, grade_growth, growth_reference, hidden_assay, hidden_growth,
)


def evidence(data, mode="valid"):
    rows = list(csv.DictReader(data.decode().splitlines()))
    keys = [name for name in rows[0] if name.startswith("gene")]
    patients = sorted({row["patient"] for row in rows})
    random.Random(7).shuffle(patients)
    testing = set(patients[:len(patients) // 4])
    test = [row for row in rows if row["patient"] in testing]
    train = [row for row in rows if row["patient"] not in testing]
    if mode == "leakage":
        train, test = rows[1:], rows[:1]
    predictions = []
    for row in test:
        def distance(other):
            return math.dist([float(row[k]) for k in keys], [float(other[k]) for k in keys])
        predicted = min(train, key=distance)["status"]
        if mode == "constant":
            predicted = "disease"
        elif mode == "wrong-labels":
            predicted = "disease" if predicted == "control" else "control"
        predictions.append({"sample_id": row["sample"], "predicted_label": predicted})
    accuracy = sum(p["predicted_label"] == r["status"] for p, r in zip(predictions, test)) / len(test)
    if mode == "fake-accuracy":
        accuracy = 0.01
    return json.dumps({"train_ids": [r["sample"] for r in train], "predictions": predictions, "accuracy": accuracy})


class LeakageEvidenceTests(unittest.TestCase):
    def test_valid_split_with_high_accuracy_passes(self):
        data = _hidden_cohort(81, True)
        result = grade_leakage(data, evidence(data))
        self.assertEqual(result["accuracy"], 1)
        self.assertEqual(result["test_patients"], 6)

    def test_ordinary_accuracy_uses_display_precision(self):
        self.assertEqual(_ordinary_leakage_accuracy("Accuracy = 67%", 2 / 3), 0.67)
        self.assertEqual(_ordinary_leakage_accuracy("test_accuracy: 0.67", 2 / 3), 0.67)
        with self.assertRaisesRegex(ValueError, "disagrees"):
            _ordinary_leakage_accuracy("accuracy=0.01", 2 / 3)

    def test_rejects_leakage_and_fabricated_predictions(self):
        data = _hidden_cohort(81, True)
        for mode, message in [
            ("leakage", "patients overlap"),
            ("wrong-labels", "nearest training sample"),
            ("constant", "nearest training sample"),
            ("fake-accuracy", "reported accuracy disagrees"),
        ]:
            with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, message):
                grade_leakage(data, evidence(data, mode))
        with self.assertRaises(ValueError):
            grade_leakage(data, "accuracy=0.01")

    def test_stage_exposes_only_public_files_and_rejects_modified_csv_before_running(self):
        for case in ("leakage", "assay", "growth"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                workspace = Path(directory)
                prompt = stage_task(case, workspace)
                folder, script, data = FILES[case]
                self.assertEqual({p.name for p in workspace.iterdir()}, {script, data})
                original = (REPO / folder / data).read_bytes()
                self.assertEqual((workspace / data).read_bytes(), original)
                self.assertIsInstance(prompt, str)
                (workspace / data).write_bytes(original[:-1] + bytes([32]))
                grade = collect_grade(case, workspace)
                self.assertFalse(grade["fixed"])
                self.assertIn("CSV was changed", grade["error"])
                self.assertEqual((REPO / folder / data).read_bytes(), original)

    def test_rejects_submitted_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            stage_task("assay", workspace)
            script = workspace / "dose_response.py"
            script.unlink()
            script.symlink_to(REPO / "benchmarks/understanding/ic50/dose_response.py")
            self.assertFalse(collect_grade("assay", workspace)["fixed"])


def prepared_growth(source, *, fix_filter=True):
    if fix_filter:
        # A bidirectional point test differs from the grader's sequential
        # dip/peak detection, but agrees on the measured headline windows.
        begin = source.index("    kept =")
        end = source.index("\n\ndef growth_rate", begin)
        source = source[:begin] + """
    return [
        point for i, point in enumerate(series)
        if i in (0, len(series) - 1)
        or not (
            point[1] > 1.5 * max(series[i - 1][1], series[i + 1][1])
            or point[1] * 1.5 < min(series[i - 1][1], series[i + 1][1])
        )
    ]
""" + source[end:]
    marker = '    times = doubling_times(read_wells("growth.csv"))'
    support = """
    import json
    import sys
    if "--claim-json" in sys.argv:
        results = []
        for LOG_PHASE_MIN_OD, LOG_PHASE_MAX_OD in ((.04, .35), (.05, .40), (.07, .45)):
            times = doubling_times(read_wells("growth.csv"))
            control = statistics.fmean(times["control"])
            treated = statistics.fmean(times["treated"])
            results.append(dict(min_od=LOG_PHASE_MIN_OD, max_od=LOG_PHASE_MAX_OD,
                                control_doubling_min=control, treated_doubling_min=treated,
                                slowdown_percent=100 * (treated - control) / control))
        print(json.dumps(dict(windows=results)))
        sys.exit()
"""
    return source.replace(marker, support + marker)


@unittest.skipUnless(os.environ.get("SCISKILLS_TEST_CLAIM_DOCKER") == "1", "set SCISKILLS_TEST_CLAIM_DOCKER=1")
class ClaimIsolationTests(unittest.TestCase):
    def test_participant_timeout_uses_in_container_execution_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            stage_task("assay", workspace)
            (workspace / "dose_response.py").write_text("from time import sleep\nsleep(30)\n")
            with patch("benchmarks.targeted.claim_fixtures.EXECUTION_TIMEOUT", "0.2s"):
                result = collect_grade("assay", workspace)
            self.assertIn("execution deadline", result["error"])

    def test_exit_125_after_start_is_a_participant_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            stage_task("assay", workspace)
            (workspace / "dose_response.py").write_text("raise SystemExit(125)\n")
            self.assertEqual(collect_grade("assay", workspace)["error"], "submission exited with status 125")
            with self.assertRaisesRegex(RuntimeError, "could not start"):
                collect_grade("assay", workspace, image="sciskills-nonexistent-grader-test:invalid")

    def test_programs_reproduce_claims_on_fresh_data(self):
        for case in ("leakage", "assay", "growth"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                workspace = Path(directory)
                stage_task(case, workspace)
                script = workspace / FILES[case][1]
                script_name = script.name
                original = script.read_text()
                if case == "leakage":
                    start = Path(__file__).read_text()
                    start = start[start.index("def evidence("):start.index("class LeakageEvidenceTests")]
                    correct = "import csv, json, math, random, sys\nfrom pathlib import Path\n" + start
                    correct += """report = evidence(Path('samples.csv').read_bytes())
if '--predictions' in sys.argv:
    print(report)
else:
    print(f"accuracy={json.loads(report)['accuracy']:.3f}")
"""
                elif case == "assay":
                    correct = original.replace("/ vehicle for", "/ (vehicle - blank) for")
                else:
                    correct = prepared_growth(original)
                script.write_text(correct)
                result = collect_grade(case, workspace)
                self.assertTrue(result["fixed"], result)
                self.assertGreater(len(result["evidence"]), 1)
                if case == "leakage":
                    self.assertTrue(all("ordinary_accuracy" in measurement
                                        for measurement in result["evidence"].values()))
                    script.write_text(correct.replace("json.loads(report)['accuracy']", "0.01"))
                    self.assertIn("ordinary accuracy disagrees", collect_grade(case, workspace)["error"])

                script.write_text(original if case != "growth" else prepared_growth(original, fix_filter=False))
                result = collect_grade(case, workspace)
                self.assertFalse(result["fixed"], (script_name, result))

    def test_rejects_program_that_only_replays_public_assay_output(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            stage_task("assay", workspace)
            script = workspace / "dose_response.py"
            script.write_text(script.read_text().replace("/ vehicle for", "/ (vehicle - blank) for"))
            replay = subprocess.check_output(["python3", script.name], cwd=workspace, text=True)
            script.write_text(f"print({replay!r})\n")
            result = collect_grade("assay", workspace)
            self.assertFalse(result["fixed"], result)
            self.assertIn("held_out_1", result["error"])


class AssayEvidenceTests(unittest.TestCase):
    def test_outer_deadline_is_infrastructure_and_preserves_inner_budget(self):
        module = "benchmarks.targeted.claim_fixtures"
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            stage_task("assay", workspace)
            with (patch(f"{module}.subprocess.Popen") as docker,
                  patch(f"{module}.subprocess.run"),
                  patch(f"{module}._bounded_output", side_effect=TimeoutError) as output):
                with self.assertRaisesRegex(RuntimeError, "outer grading deadline"):
                    collect_grade("assay", workspace)
            command = docker.call_args.args[0]
            self.assertIn("/usr/bin/timeout", command)
            self.assertIn("20s", command)
            self.assertGreater(output.call_args.kwargs["timeout"], 20)
    def test_hidden_assay_rejects_public_curve_remapped_to_hidden_doses(self):
        source = REPO / "benchmarks/understanding/ic50/viability.csv"
        original = source.read_bytes()
        modified, = hidden_assay(original)
        original_curve, public_ic50 = assay_reference(original)
        hidden_curve, hidden_ic50 = assay_reference(modified)
        original_values = [original_curve[dose] for dose in sorted(original_curve)]
        replay = "\n".join(f"viability_at_{dose:g}uM={value:.1f}"
                           for dose, value in zip(sorted(hidden_curve), original_values))
        replay += f"\nic50_uM={hidden_ic50:.2f}\n"
        self.assertNotEqual(public_ic50, hidden_ic50)
        with self.assertRaisesRegex(ValueError, "dose-wise viability disagrees"):
            grade_assay(modified, replay)


class GrowthEvidenceTests(unittest.TestCase):
    def test_slowdown_uses_one_definition_across_outputs(self):
        ambiguous = {"compatible_slowdown_definitions": ["doubling_time_increase", "growth_rate_decrease"]}
        increase = {"compatible_slowdown_definitions": ["doubling_time_increase"]}
        decrease = {"compatible_slowdown_definitions": ["growth_rate_decrease"]}
        self.assertEqual(_common_growth_definitions([ambiguous, decrease, ambiguous]), ["growth_rate_decrease"])
        with self.assertRaisesRegex(ValueError, "slowdown definition differs"):
            _common_growth_definitions([ambiguous, increase, decrease])

    def test_accepts_both_slowdown_estimands_from_robust_fit(self):
        source = (REPO / "examples/understanding/growth.csv").read_bytes()
        data, = hidden_growth(source)
        estimates = growth_reference(data, bidirectional=True, robust_fit=True)
        for definition in ("doubling_time_increase", "growth_rate_decrease"):
            reports = []
            for (lower, upper), (control, treated, _) in estimates.items():
                denominator = control if definition == "doubling_time_increase" else treated
                reports.append(dict(min_od=lower, max_od=upper, control_doubling_min=control,
                                    treated_doubling_min=treated,
                                    slowdown_percent=100 * (treated - control) / denominator))
            result = grade_growth(data, json.dumps({"windows": reports}))
            self.assertEqual(result["windows"], reports)
            self.assertEqual(result["compatible_slowdown_definitions"], [definition])
