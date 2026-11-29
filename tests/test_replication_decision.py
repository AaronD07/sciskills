import unittest

from benchmarks.replication.decision import screen


class ReplicationDecisionTest(unittest.TestCase):
    def test_requires_repeated_shared_failures_and_two_independent_repairs(self):
        rows, signatures = [], {}
        for case in ("noisy-blackbox-optimization", "traffic-flux-inversion"):
            for model in ("terra", "sonnet"):
                for rep in (1, 2, 3):
                    key = (case, model, rep)
                    signatures[key] = "unverified objective" if rep < 3 else None
                    image = "/".join(map(str, key))
                    for arm in ("draft", "ordinary", "existing", "refined"):
                        passed = rep == 3 or (
                            arm == "refined" and rep == 1 and model == "sonnet"
                        )
                        rows.append(
                            dict(
                                track="optimization",
                                case=case,
                                model=model,
                                repetition=rep,
                                image=image,
                                arm=arm,
                                parent=None if arm == "draft" else image,
                                correct=passed,
                            )
                        )
        self.assertEqual(screen(rows, "optimization", signatures)["winner"], "refined")
        self.assertIsNone(screen(rows[:-1], "optimization", signatures)["winner"])
        self.assertIsNone(screen(rows, "optimization", {})["winner"])
        rows[-1]["correct"] = False
        self.assertIsNone(screen(rows, "optimization", signatures)["winner"])
        rows[-1]["parent"] = "different"
        with self.assertRaisesRegex(ValueError, "parent"):
            screen(rows, "optimization", signatures)
