import gzip
import io
import json
import os
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from benchmarks.replication import miplib


MPS = """* unpublished instance explanation
NAME          private-name
ROWS
 N  COST
 G  DEMAND
COLUMNS
    MARK0000  'MARKER'                 'INTORG'
    SELECT    COST                 2   DEMAND              1
    MARK0001  'MARKER'                 'INTEND'
    AMOUNT    COST                 1   DEMAND              1
RHS
    RHS1      DEMAND             1.5
BOUNDS
 BV BND1      SELECT
 UP BND1      AMOUNT               1
ENDATA
"""


class MiplibTests(unittest.TestCase):
    def setUp(self):
        if miplib.highspy is None:
            self.skipTest("MIPLIB verifier dependencies are unavailable")
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.source = Path(folder.name) / "source.mps"
        self.problem = Path(folder.name) / "problem.mps"
        self.source.write_text(MPS)
        miplib.anonymize(self.source, self.problem)

    def mark(self, vector, objective=2.5):
        return miplib.check(self.problem, json.dumps(vector).encode(), objective)

    def test_preserves_numeric_problem_and_certifies_reference(self):
        examined = self.problem.read_text()
        for text in ("private-name", "unpublished", "DEMAND", "SELECT", "AMOUNT"):
            self.assertNotIn(text, examined)
        bound, reference = miplib.certify(self.problem, 2.5, 10)
        self.assertAlmostEqual(bound, 2.5)
        self.assertEqual(self.mark(reference)["correct"], True)

    def test_distinguishes_infeasible_and_wrong_objective(self):
        for vector in ({}, {"x1": 1.5}, {"x0": 0.75, "x1": 0.75}, {"x0": 2}):
            with self.subTest(vector=vector):
                self.assertEqual(self.mark(vector), {"correct": False, "status": "infeasible"})
        self.assertEqual(self.mark({"x0": 1, "x1": 1}),
                         {"correct": False, "status": "objective_mismatch"})

    def test_rejects_nonfinite_unknown_duplicate_and_non_numeric_assignments(self):
        for artifact in (b'{"x0":NaN}', b'{"x0":Infinity}', b'{"x0":1e999}',
                         b'{"x0":true}', b'{"x0":"1"}', b'{"x1":0.5,"x1":0.75}',
                         b'{"foreign":1}', b'[]', b'{"x0":' + b'1' * 390 + b'}'):
            with self.subTest(artifact=artifact):
                self.assertEqual(miplib.check(self.problem, artifact, 2.5),
                                 {"correct": False, "status": "invalid_artifact"})

    def test_rounds_integer_coords_before_recomputing_scaled_objective(self):
        self.source.write_text("""NAME          scaled
ROWS
 N  COST
 L  PROHIBIT
 G  DEMAND
COLUMNS
    MARK0000  'MARKER'                 'INTORG'
    PICK      COST             -1e8    PROHIBIT            1
    MARK0001  'MARKER'                 'INTEND'
    AMOUNT    COST                 1   DEMAND              1
RHS
    RHS1      DEMAND               1
BOUNDS
 BV BND1      PICK
ENDATA
""")
        miplib.anonymize(self.source, self.problem)
        _, reference = miplib.certify(self.problem, 1, 10)
        self.assertTrue(self.mark(reference, 1)["correct"])
        self.assertEqual(
            self.mark({"x0": 1e-8, "x1": 2}, 1),
            {"correct": False, "status": "objective_mismatch"},
        )
        self.assertTrue(self.mark({"x0": 1e-8, "x1": 1}, 1)["correct"])

    def test_rejects_missing_independent_agreement(self):
        with self.assertRaises(RuntimeError):
            miplib.certify(self.problem, 3, 10)


class MiplibContainerTests(unittest.TestCase):
    @unittest.skipUnless(
        os.environ.get("SCISKILLS_TEST_MIPLIB_DOCKER"),
        "enable the synthetic local Docker integration test explicitly",
    )
    def test_preflight_prepare_and_snapshot_grade(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            compressed = gzip.compress(MPS.encode())
            published = b"=opt= synthetic 2.5\n"
            entry = dict(id="synthetic", source="MIPLIB",
                         url="test://model", sha256=miplib._sha(compressed))
            reservations = folder / "reservations.json"
            reservations.write_text(json.dumps({"tracks": {"optimization": [entry]}}))
            artifact = folder / "solution.json"

            def fetch(path, url, digest):
                data = compressed if url == entry["url"] else published
                self.assertEqual(miplib._sha(data), digest)
                return data

            with (patch.object(miplib, "CACHE", folder),
                  patch.object(miplib, "RESERVATIONS", reservations),
                  patch.object(miplib, "PUBLISHED_SHA", miplib._sha(published)),
                  patch.object(miplib, "_fetch", side_effect=fetch)):
                self.assertEqual(miplib.grade(entry, "invalid")["correct"], None)
                receipt = miplib.preflight(entry)
                if "image_id" in receipt:
                    self.addCleanup(
                        miplib._docker, "image", "rm", "-f", receipt["image_id"], check=True
                    )
                self.assertTrue(receipt["ready"], receipt)
                self.assertNotIn("published_optimum", receipt)
                image, prompt = miplib.prepare(entry)
                self.assertEqual(receipt["image_id"], image)
                self.assertEqual(miplib.preflight(entry), receipt)
                self.assertNotIn("synthetic", prompt)
                self.assertFalse(miplib.grade(entry, image)["correct"])
                self.assertEqual(miplib.grade(entry, "invalid")["correct"], None)
                artifact.write_text('{"x0":1,"x1":0.5}')
                with miplib._control_container(image) as container:
                    miplib._docker("cp", str(artifact), container + ":/work/solution.json", check=True)
                    snapshot = miplib._docker("commit", container, check=True).stdout.decode().strip()
                    try:
                        self.assertTrue(miplib.grade(entry, snapshot)["correct"])
                    finally:
                        miplib._docker("image", "rm", snapshot, check=True)


class MiplibArtifactTests(unittest.TestCase):
    def test_tar_requires_a_single_bounded_regular_solution_file(self):
        def archive(*members):
            payload = io.BytesIO()
            with tarfile.open(fileobj=payload, mode="w") as output:
                for member in members:
                    output.addfile(member, io.BytesIO(b"{}"))
            return payload.getvalue()

        regular = tarfile.TarInfo("solution.json")
        regular.size = 2
        self.assertEqual(miplib._read_tar(archive(regular)), b"{}")
        symlink = tarfile.TarInfo("solution.json")
        symlink.type = tarfile.SYMTYPE
        symlink.linkname = "/work/problem.mps"
        self.assertIsNone(miplib._read_tar(archive(symlink)))
        self.assertIsNone(miplib._read_tar(archive(regular, regular)))
        self.assertIsNone(miplib._read_tar(b"x" * (miplib.MAX_ARTIFACT + 10241)))
