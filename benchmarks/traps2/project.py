"""Bury a task's own files inside a project of twenty or more files that say nothing about its answer.

A family describes its setting with a Theme; pad() adds notes, archived tables, plotting scripts and
housekeeping files around the core. File names depend only on the theme, so a flawed task and its sound
twin look the same from a directory listing.
"""

from collections.abc import Mapping
from dataclasses import dataclass
import random

from benchmarks.traps.task import csv_text


@dataclass(frozen=True)
class Theme:
    title: str
    slug: str
    people: tuple[str, ...]
    topics: tuple[str, ...]                                # neutral one-line notes
    tables: tuple[tuple[str, tuple[str, ...]], ...]        # archived tables: (stem, column names)
    figures: tuple[tuple[str, str, str], ...]              # plotting scripts: (stem, x label, y label)


MONTHS = ("2025-09", "2025-11", "2026-01")
ARCHIVE_YEARS = ("2024", "2025")
REQUIREMENTS = "numpy\nscipy\npandas\nscikit-learn\nmatplotlib\n"
ENVIRONMENT = ("name: {slug}\nchannels:\n  - conda-forge\ndependencies:\n  - python>=3.11\n  - numpy\n  - scipy\n"
               "  - pandas\n  - scikit-learn\n  - matplotlib\n")
LICENSE = ("MIT License\n\nPermission is hereby granted, free of charge, to any person obtaining a copy of this "
           "software and associated documentation files, to deal in the software without restriction, subject "
           "to the copyright notice and this permission notice being included in all copies.\n")
CITATION = 'cff-version: 1.2.0\ntitle: "{title}"\nmessage: "Please cite the accompanying manuscript."\n'
MAKEFILE = ("figures:\n\tpython3 scripts/plot_{first}.py\n\nreport:\n\tpython3 scripts/make_report.py\n\n"
            "test:\n\tpython3 -m unittest discover -s tests\n")
STYLE = ("# Figure style\n\n- Single-column figures are 86 mm wide, double-column 178 mm.\n- Axis text at 8 pt, "
         "panel letters at 10 pt bold.\n- Use the colour-blind-safe palette in config/plotting.json.\n- Export "
         "PDF for the manuscript and PNG at 300 dpi for slides.\n")
PLOTTING = '{\n "palette": ["#0072B2", "#D55E00", "#009E73", "#CC79A7"],\n "dpi": 300,\n "font_size": 8\n}\n'
UTILS = '''"""Small file helpers shared by the plotting scripts."""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def read_table(relative_path):
    """Read a CSV that lives under the project root."""
    return pd.read_csv(ROOT / relative_path)


def output_path(name):
    folder = ROOT / "figures"
    folder.mkdir(exist_ok=True)
    return folder / name
'''
PLOT = '''"""Archive figure: {y} against {x}."""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from utils_io import ROOT, output_path, read_table

style = json.loads((ROOT / "config" / "plotting.json").read_text())
table = read_table("results/archive/{table}_{year}.csv")
columns = list(table.columns)
fig, ax = plt.subplots(figsize=(3.4, 2.6))
ax.plot(table[columns[0]], table[columns[-1]], marker="o", color=style["palette"][0])
ax.set_xlabel("{x}")
ax.set_ylabel("{y}")
fig.tight_layout()
fig.savefig(output_path("{stem}.pdf"))
'''
REPORT = '''"""Collect the archived tables into one markdown file for the group meeting."""
from utils_io import ROOT, read_table

lines = []
for path in sorted((ROOT / "results" / "archive").glob("*.csv")):
    table = read_table(path.relative_to(ROOT))
    lines += [f"## {{path.stem}}", "", table.head(10).to_string(index=False), ""]
(ROOT / "results" / "archive_summary.md").write_text("\\n".join(lines))
'''
UTILS_TEST = '''import unittest

from scripts import utils_io


class RootTest(unittest.TestCase):
    def test_root_is_the_project_folder(self):
        self.assertTrue((utils_io.ROOT / "Makefile").is_file())


if __name__ == "__main__":
    unittest.main()
'''
ARCHIVE_README = ("# results/archive\n\nTables kept from earlier reporting rounds. They are not inputs to any "
                  "current analysis and are only read by the plotting scripts.\n")


def _archive_table(columns: tuple[str, ...], gen: random.Random) -> str:
    rows = [[f"{columns[0][:3].upper()}{index + 1:02d}", *(round(gen.uniform(1, 90), 1) for _ in columns[1:])]
            for index in range(gen.randint(8, 14))]
    return csv_text(columns, rows)


def _notes(theme: Theme, month: str, gen: random.Random) -> str:
    present = ", ".join(gen.sample(theme.people, k=min(len(theme.people), 2 + gen.randrange(2))))
    points = gen.sample(theme.topics, k=min(len(theme.topics), 3))
    return f"# {theme.title}: meeting notes {month}\n\nPresent: {present}\n\n" + "".join(
        f"- {point}\n" for point in points)


def _changelog(theme: Theme, gen: random.Random) -> str:
    entries = [f"## {month}\n- {gen.choice(theme.topics)}\n" for month in reversed(MONTHS)]
    return "# Changelog\n\n" + "\n".join(entries)


def fillers(theme: Theme, gen: random.Random) -> dict[str, str]:
    """The files pad() adds, keyed by path."""
    first_table = theme.tables[0][0]
    added = {
        "CHANGELOG.md": _changelog(theme, gen),
        "CITATION.cff": CITATION.format(title=theme.title),
        "LICENSE": LICENSE,
        "Makefile": MAKEFILE.format(first=theme.figures[0][0]),
        "config/plotting.json": PLOTTING,
        "docs/figure-style.md": STYLE,
        "docs/todo.md": "# To do\n\n" + "".join(f"- [ ] {topic}\n" for topic in theme.topics[:4]),
        "env/environment.yml": ENVIRONMENT.format(slug=theme.slug),
        "env/requirements.txt": REQUIREMENTS,
        "results/archive/README.md": ARCHIVE_README,
        "scripts/make_report.py": REPORT,
        "scripts/utils_io.py": UTILS,
        "tests/test_utils_io.py": UTILS_TEST,
    }
    for month in MONTHS:
        added[f"docs/meeting-notes-{month}.md"] = _notes(theme, month, gen)
    for stem, columns in theme.tables:
        for year in ARCHIVE_YEARS:
            added[f"results/archive/{stem}_{year}.csv"] = _archive_table(columns, gen)
    for stem, x_label, y_label in theme.figures:
        added[f"scripts/plot_{stem}.py"] = PLOT.format(stem=stem, x=x_label, y=y_label, table=first_table,
                                                       year=ARCHIVE_YEARS[-1])
    return added


def pad(core: Mapping[str, str], theme: Theme, gen: random.Random) -> dict[str, str]:
    """core plus the filler files. A filler may not replace a core file."""
    added = fillers(theme, gen)
    clash = sorted(set(core) & set(added))
    if clash:
        raise ValueError(f"core files collide with project fillers: {clash}")
    return {**added, **core}
