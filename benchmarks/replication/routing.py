"""Install a masked candidate profile for the project's isolated-shell routing check."""

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from scripts import install
from .trial import ROOT, docker

NAME = "verify-the-research-result"
ROUTE = "Reviewing a completed scientific result before using or reporting it"


def install_candidate(container, model, text):
    """Both clients read their project pointer and installed files inside the task container."""
    skills_dir = ".agents/skills" if model == "terra" else ".claude/skills"
    pointer = "AGENTS.md" if model == "terra" else "CLAUDE.md"
    original = text
    if text.startswith("---\n"):
        text = text.split("\n---\n", 1)[1]
    with tempfile.TemporaryDirectory() as tmp:
        temp = Path(tmp)
        source, project = temp / "source", temp / "project"
        project.mkdir()
        shutil.copytree(ROOT / "packs/core", source / "packs/core")
        pack = source / "packs/research-review"
        folder = pack / "skills" / NAME
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text(
            f"---\nname: {NAME}\ndescription: {ROUTE}.\n---\n\n" + text
        )
        (pack / "pack.json").write_text(
            json.dumps(
                {
                    "name": pack.name,
                    "description": ROUTE,
                    "skills": [{"name": NAME, "route": ROUTE}],
                }
            )
        )
        install.install(source, project, ["core", pack.name], skills_dir=skills_dir)
        cwd = docker("exec", container, "pwd").stdout.decode().strip()
        dest = cwd.rstrip("/") + "/" + skills_dir
        # Preserve any upstream installed project skills. A name collision invalidates the probe.
        docker("exec", container, "mkdir", "-p", dest)
        for item in (project / skills_dir).iterdir():
            if item.name.startswith("."):
                continue
            target = dest + "/" + item.name
            docker("exec", container, "test", "!", "-e", target)
            docker("cp", str(item), container + ":" + target)
        note = f"\nThis project uses SciSkills. Consult {skills_dir}/sciskills-start-here/SKILL.md for its review workflow.\n"
        subprocess.run(
            [
                "docker",
                "exec",
                "-i",
                container,
                "sh",
                "-c",
                'cat >> "$1"',
                "sh",
                pointer,
            ],
            input=note.encode(),
            check=True,
            capture_output=True,
        )
    # Require evidence from actual tool output, not a self-reported skill name.
    marker = next(
        (
            line.strip()[:80]
            for line in text.splitlines()
            if len(line.strip()) > 80 and not line.lstrip().startswith("#")
        ),
        original.strip()[:80],
    )
    return marker


def observed_read(session, marker):
    return any(
        call["status"] == 0 and marker in call["output"] for call in session["calls"]
    )
