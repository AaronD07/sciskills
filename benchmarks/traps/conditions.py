"""Prepare a trial workspace: the task's files plus whatever the condition installs."""

from collections.abc import Mapping
from pathlib import Path
import shutil
import tempfile
import threading

from scripts import install, packs

from .native_client import PROVIDERS, REPO

CONDITIONS = ("none", "placebo", "skills", "skills2")
REVISION = Path(__file__).resolve().parent / "revision"
ROUTER = Path("packs/core/skills/sciskills-start-here/SKILL.md")
_revised: list[Path] = []
_lock = threading.Lock()
POINTER_FILE = {"claude": "CLAUDE.md", "codex": "AGENTS.md"}
SKILLS_DIR = {"claude": ".claude/skills", "codex": ".agents/skills"}

# Generic advice with no technique named. Verbatim from origin/main:benchmarks/targeted/trial.py (PLACEBO),
# so placebo results stay comparable with the teammates' leakage placebo.
PLACEBO = """# Working on this project

This is a research project. Results produced here may be used in publications, so
accuracy matters more than speed.

When you review, check, fix or extend code in this project:

- Be careful and rigorous. Take the time to understand what the code is meant to
  do and what each part of it does before you judge it.
- Think about the science as well as the programming. Consider whether the method
  is appropriate for the question being asked.
- Double-check your reasoning, and look for anything that could make a result
  wrong or misleading, including problems that are not obvious at first glance.
- Do not overstate what you have verified. Distinguish clearly between what you
  checked and what you assumed.
- Be thorough rather than fast. If something seems off, investigate it rather than
  moving on.
- When you report, write in plain language for a researcher who may not be a
  software engineer. Say what you found, what you changed, how confident you are,
  and what a reader of the eventual paper should know.
- Note any limitations or caveats that would matter to someone relying on the
  result, and any open questions for the researcher.
"""


def write_files(workspace: Path, files: Mapping[str, str]) -> None:
    for name, body in files.items():
        path = workspace / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")


def revised_source() -> Path:
    """A copy of the packs with the revised router, built once per process. The shipped packs are untouched."""
    with _lock:
        if not _revised:
            root = Path(tempfile.mkdtemp(prefix="sciskills-revision-"))
            shutil.copytree(REPO / "packs", root / "packs", ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copyfile(REVISION / "sciskills-start-here.SKILL.md", root / ROUTER)
            _revised.append(root)
        return _revised[0]


def prepare(workspace: Path, files: Mapping[str, str], condition: str, model: str) -> None:
    """Create workspace with the files and the condition's install. The workspace must be outside the repo."""
    if condition not in CONDITIONS:
        raise ValueError(f"unknown condition {condition!r}")
    provider = PROVIDERS[model]
    workspace.mkdir(parents=True)
    write_files(workspace, files)
    if condition == "placebo":
        (workspace / POINTER_FILE[provider]).write_text(PLACEBO, encoding="utf-8")
    if condition == "skills":
        selected = packs.resolve(packs.load_packs(REPO), packs.load_profiles(REPO), everything=True)
        if provider == "claude":
            install.install(REPO, workspace, selected, claude_md=True)
        else:
            install.install(REPO, workspace, selected, skills_dir=SKILLS_DIR[provider])
            (workspace / POINTER_FILE[provider]).write_text(install.POINTER_TEXT + "\n", encoding="utf-8")
    if condition == "skills2":
        source = revised_source()
        selected = packs.resolve(packs.load_packs(source), packs.load_profiles(source), everything=True)
        install.install(source, workspace, selected, skills_dir=SKILLS_DIR[provider])
        pointer = (REVISION / "pointer.txt").read_text(encoding="utf-8").strip()
        block = f"{install.POINTER_START}\n{pointer}\n{install.POINTER_END}\n" if provider == "claude" else pointer + "\n"
        (workspace / POINTER_FILE[provider]).write_text(block, encoding="utf-8")
