import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "packs/compute-env/skills"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


deps = load("deps_check", SKILLS / "dependency-doctor/scripts/deps_check.py")
slurm = load("slurm_lint", SKILLS / "hpc-jobs/scripts/slurm_lint.py")


class DepsCheckTests(unittest.TestCase):
    def project(self, files):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text)
        return deps.check(root)

    def rules(self, report):
        return sorted(f["rule"] for f in report["findings"])

    def test_detects_undeclared_unpinned_unused_and_no_lock(self):
        report = self.project({
            "pyproject.toml": '[project]\nname = "x"\ndependencies = ["numpy>=1.24", "pandas", "scikit-learn==1.4.0", "requests>=2"]\n',
            "src/pkg/__init__.py": "",
            "src/pkg/a.py": "import os\nimport numpy as np\nimport pandas as pd\nfrom sklearn import svm\nimport matplotlib.pyplot as plt\nfrom pkg import b\n",
            "src/pkg/b.py": "",
        })
        self.assertEqual(self.rules(report), ["no-lock", "undeclared", "unpinned", "unused"])
        undeclared = [f["message"] for f in report["findings"] if f["rule"] == "undeclared"]
        self.assertIn("matplotlib", undeclared[0])

    def test_requirements_and_lockfile(self):
        report = self.project({
            "requirements.txt": "numpy==1.26.4\nPyYAML>=6  # config\n",
            "requirements-lock.txt": "numpy==1.26.4\npyyaml==6.0.1\n",
            "run.py": "import numpy\nimport yaml\n",
        })
        self.assertEqual(report["findings"], [])

    def test_conda_pip_mix_and_removed_api(self):
        report = self.project({
            "environment.yml": "name: lab\ndependencies:\n  - numpy=1.26\n  - pip\n  - pip:\n    - umap-learn==0.5.5\n",
            "conda-lock.yml": "",
            "a.py": "import numpy as np\nimport umap\nx = np.float(1)\ny = np.NaN\nz = np.float64(2)  # np.float in a comment\narea = np.trapz([1])\n",
        })
        removed = [f for f in report["findings"] if f["rule"] == "removed-api"]
        self.assertEqual([f["severity"] for f in removed], ["error", "error", "warning"])
        self.assertIn("np.nan", removed[1]["message"])
        self.assertIn("conda-pip-mix", self.rules(report))
        self.assertNotIn("undeclared", self.rules(report))

    def test_no_dependency_file(self):
        report = self.project({"a.py": "import numpy\n"})
        self.assertIn("undeclared", self.rules(report))


class SlurmLintTests(unittest.TestCase):
    def lint(self, text):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "job.sh"
            path.write_text(text)
            return sorted(f["rule"] for f in slurm.lint(path))

    def test_bad_script(self):
        rules = self.lint("#!/bin/bash\n#SBATCH --array=1-10\n#SBATCH -o out.log\n#SBATCH -c 8\n"
                          "module load python\n#SBATCH --time=1:00:00\nexport OMP_NUM_THREADS=16\npython run.py\n")
        self.assertEqual(rules, ["array-log-clash", "array-unused", "buffered-python", "ignored-directive",
                                 "no-fail-fast", "no-memory", "no-time", "thread-mismatch"])

    def test_good_script(self):
        rules = self.lint("#!/bin/bash\n#SBATCH --array=1-10%5\n#SBATCH --output=logs/%A_%a.out\n"
                          "#SBATCH --cpus-per-task=4\n#SBATCH --mem=8G\n#SBATCH --time=01:00:00\n"
                          "set -euo pipefail\nexport OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK\n"
                          "srun python -u run.py --task \"$SLURM_ARRAY_TASK_ID\"\n")
        self.assertEqual(rules, [])

    def test_missing_thread_setting(self):
        rules = self.lint("#!/bin/bash\n#SBATCH --cpus-per-task=4\n#SBATCH --mem=1G\n#SBATCH -t 10\nset -e\n./run\n")
        self.assertEqual(rules, ["thread-mismatch"])


if __name__ == "__main__":
    unittest.main()
