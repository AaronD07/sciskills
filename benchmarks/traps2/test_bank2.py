"""Seeds stay disjoint and expensive task builds are cached by source."""
from concurrent.futures import ThreadPoolExecutor
import tempfile
import time
import types
import unittest
from pathlib import Path

from benchmarks.traps import bank
from benchmarks.traps.task import make_task, number
from benchmarks.traps2 import bank2


def fake_family(folder: Path, value: float = 2.0):
    source = folder / "fake.py"
    source.write_text(f"VALUE = {value}\n")
    calls = []

    def build(variant, seed):
        calls.append((variant, seed))
        key = {"x": number(value, 0.1, trap=9.0) if variant.startswith("L") else number(value, 0.1)}
        return make_task("fake", variant, "build", seed, {"data/a.csv": f"v\n{seed}\n"}, "Do it. answer.json", key,
                         ("s",))

    return types.SimpleNamespace(NAME="fake", __file__=str(source), build=build, calls=calls)


class Bank2Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_seed_sets_do_not_overlap_each_other_or_round_one(self):
        used = set(bank2.SCREEN_SEEDS) | set(bank2.DEV_SEEDS)
        self.assertEqual(len(used), len(bank2.SCREEN_SEEDS) + len(bank2.DEV_SEEDS))
        self.assertFalse(used & {bank.POC_SEED, bank.FRESH_SEED, *bank.HELDOUT_SEEDS, 11, 12})

    def test_second_build_comes_from_the_cache_and_is_identical(self):
        family = fake_family(self.folder)
        first = bank2.build(family, "L1", 301, cache=self.folder / "cache")
        again = bank2.build(family, "L1", 301, cache=self.folder / "cache")
        self.assertEqual(family.calls, [("L1", 301)])
        self.assertEqual(bank.fingerprint(first), bank.fingerprint(again))
        self.assertEqual((again.family, again.variant, again.mode, again.seed, again.skills),
                         ("fake", "L1", "build", 301, ("s",)))
        self.assertEqual(again.key["x"], first.key["x"])

    def test_a_changed_family_source_is_rebuilt(self):
        family = fake_family(self.folder)
        bank2.build(family, "C1", 301, cache=self.folder / "cache")
        Path(family.__file__).write_text("VALUE = 3.0\n")
        bank2.build(family, "C1", 301, cache=self.folder / "cache")
        self.assertEqual(len(family.calls), 2)

    def test_threads_building_one_cold_task_build_it_once(self):
        family = fake_family(self.folder)
        slow = family.build

        def build(variant, seed):
            time.sleep(0.05)
            return slow(variant, seed)

        family.build = build
        with ThreadPoolExecutor(max_workers=6) as pool:
            tasks = list(pool.map(lambda _: bank2.build(family, "L2", 301, cache=self.folder / "cache"), range(6)))
        self.assertEqual(len(family.calls), 1)
        self.assertEqual({bank.fingerprint(task) for task in tasks}, {bank.fingerprint(tasks[0])})
        self.assertEqual([p.suffix for p in (self.folder / "cache").iterdir()], [".json"])

    def test_cache_name_depends_on_the_installed_libraries(self):
        family = fake_family(self.folder)
        here = bank2.source_digest(family)
        self.assertNotEqual(here, bank2.source_digest(family, libraries="python 3.99; numpy 9"))
        self.assertIn("sklearn", bank2.LIBRARIES)

    def test_task_lists_cover_the_registered_design(self):
        family = fake_family(self.folder)
        screen = bank2.screen_tasks((family,), cache=None)
        dev = bank2.dev_tasks((family,), cache=None)
        self.assertEqual([t.task_id for t in screen],
                         ["fake-L1-s301", "fake-L1-s302", "fake-L2-s301", "fake-L2-s302"])
        self.assertEqual(len(dev), 8)
        self.assertEqual({t.variant for t in dev}, {"L1", "L2", "C1", "C2"})


if __name__ == "__main__":
    unittest.main()
