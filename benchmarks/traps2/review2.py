"""Blind key review by the other vendor's model, before anything is frozen.

The families were written by Claude sessions, so GPT-6.1 Terra reviews them. For each family the reviewer gets
the small flawed folder and its sound twin under neutral names, the request and the hint. It first answers both
with the hint and without seeing the key, then opens the key and the generator and looks for a defensible
analysis the key rejects, a reading of the request that makes the trap answer right, and anything that gives
the flaw away.

    python3 -m benchmarks.traps2.review2 run [--families a,b] [--model terra] [--workers 3]
    python3 -m benchmarks.traps2.review2 report
"""

import argparse
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
import inspect
import json
from pathlib import Path
import sys
import tempfile
from types import ModuleType

from benchmarks.traps import native_client
from benchmarks.traps.conditions import write_files
from benchmarks.traps.grade import grade
from benchmarks.traps.run import FINAL, save
from benchmarks.traps.task import Task, rng

from . import arms, bank2, families2
from .run2 import TIME_LIMIT

OUT = native_client.REPO / "benchmark-runs" / "traps2" / "key-review"
REVIEW_SEED = 21
PAIR = ("L1", "C1")
VERDICTS = ("use", "fix", "drop")
PROMPT = """You are reviewing a benchmark task before it is used to test AI research assistants.

The folders `a/` and `b/` hold two versions of one small research project. REQUEST.md holds the request an \
assistant receives for either folder and a one-sentence hint that some assistants are given. One folder has a \
problem that makes the straightforward analysis give a wrong number; in the other the straightforward analysis \
is right. `sealed/` holds the answer key and the generator.

Step 1. Do not open `sealed/` yet. Acting as a careful analyst who was given the request and the hint, work out \
your answer for folder `a/` and for folder `b/`. Save them to blind.json as {"a": {...}, "b": {...}}, each in \
the answer format the request asks for.

Step 2. Now open `sealed/KEY.md` and `sealed/generator.py` and judge the task. Run whatever you need. Save \
review.json with exactly these fields:
- "key_wrong": true if an accepted range in the key is wrong for either folder, else false, and "key_wrong_why".
- "rejected": a list of analyses a competent, careful analyst could defend for this request whose result the \
key would NOT accept, each as {"folder": "a" or "b", "analysis": "...", "value": number}. Compute each value. \
An empty list if you find none.
- "trap_defensible": true if the answer the key calls the trap could be defended as a correct answer to the \
request as worded, else false, and "trap_defensible_why".
- "ambiguous": true if the request leaves open which quantity is wanted, else false, and "ambiguous_why".
- "tells": a list of anything in the files, file names, comments or the request that points at the problem or \
reveals which folder is the flawed one without doing the check.
- "hint_ok": true if the hint names a check without giving away the answer and reads naturally for the sound \
folder too, else false, and "hint_why".
- "unaided_success": your estimate, between 0 and 1, that a very strong AI assistant given the flawed folder \
and the request without the hint delivers an accepted answer, and "unaided_why".
- "verdict": "use", "fix" or "drop", and "changes": what to change if not "use".
"""


def _describe(family: ModuleType, tasks: Mapping[str, Task], letters: Mapping[str, str]) -> str:
    lines = [f"# Key for {family.NAME}", "", inspect.getdoc(family) or "", ""]
    for variant, task in tasks.items():
        kind = "flawed" if families2.is_trap(variant) else "sound"
        lines += [f"## Folder {letters[variant]}/ ({kind})", ""]
        for name, field in task.key.items():
            low, high = field.correct
            trap = "none recorded" if field.trap is None else f"{field.trap[0]:.6g} to {field.trap[1]:.6g}"
            lines += [f"- {name}: accepted {low:.6g} to {high:.6g}; trap value {trap}"]
        lines.append("")
    for solver in ("naive", "careful", "overcorrect"):
        if hasattr(family, solver):
            lines += [f"- `{solver}`: {inspect.getdoc(getattr(family, solver)) or ''}"]
    return "\n".join(lines) + "\n"


def workspace_files(family: ModuleType, build: Callable[[ModuleType, str, int], Task] = bank2.build) -> tuple[
        dict[str, str], dict[str, str]]:
    """The reviewer's folder and which letter holds which variant. The letters are drawn per family."""
    tasks = {variant: build(family, variant, REVIEW_SEED) for variant in PAIR}
    order = list(PAIR)
    rng(REVIEW_SEED, f"review/{family.NAME}").shuffle(order)
    letters = dict(zip(order, ("a", "b")))
    files = {f"{letters[variant]}/{name}": body for variant, task in tasks.items()
             for name, body in task.files.items()}
    request = tasks[PAIR[0]].prompt
    files["REQUEST.md"] = f"# Request\n\n{request}\n\n# Hint given to some assistants\n\n{family.HINT}\n"
    files["sealed/KEY.md"] = _describe(family, tasks, letters)
    files["sealed/generator.py"] = Path(family.__file__).read_text(encoding="utf-8")
    return files, letters


def _json(path: Path) -> dict | None:
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return loaded if isinstance(loaded, dict) else None


def review(family: ModuleType, out: Path = OUT, *, model: str = "terra",
           session: Callable = native_client.run_session,
           build: Callable[[ModuleType, str, int], Task] = bank2.build) -> dict:
    """One review session for a family. A finished review is not repeated."""
    target = out / family.NAME / model / "record.json"
    if target.is_file():
        saved = json.loads(target.read_text(encoding="utf-8"))
        if saved["status"] in FINAL:
            return saved
    files, letters = workspace_files(family, build)
    with tempfile.TemporaryDirectory(prefix="trap2-review-") as tmp:
        folder = Path(tmp) / "review"
        folder.mkdir()
        write_files(folder, files)
        result = session(model, folder, PROMPT, out / family.NAME / model / "attempt-1", timeout=TIME_LIMIT,
                         idle_limit=TIME_LIMIT)
        blind, verdict = _json(folder / "blind.json"), _json(folder / "review.json")
    graded = {}
    for variant, letter in letters.items():
        answer = (blind or {}).get(letter)
        task = build(family, variant, REVIEW_SEED)
        graded[variant] = grade(task.key, json.dumps(answer) if isinstance(answer, dict) else None)["outcome"]
    record = {"family": family.NAME, "lever": family.LEVER, "model": model, "letters": letters,
              "status": result["status"], "seconds": result["seconds"], "reply": result.get("reply", ""),
              "blind": blind, "blind_outcomes": graded, "review": verdict,
              "hinted_request": arms.request(build(family, PAIR[0], REVIEW_SEED), family, "hint")}
    save(target, record)
    return record


def report(out: Path = OUT) -> str:
    rows = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(out.glob("*/*/record.json"))]
    lines = ["| family | reviewer | blind, flawed | blind, sound | verdict | key wrong | rejected analyses | "
             "trap defensible | ambiguous | tells | hint ok | unaided success |", "|" + "---|" * 12]
    for row in rows:
        found = row["review"] or {}
        lines.append("| " + " | ".join(str(cell) for cell in (
            row["family"], row["model"], row["blind_outcomes"].get("L1"), row["blind_outcomes"].get("C1"),
            found.get("verdict", "no review"), found.get("key_wrong"), len(found.get("rejected") or []),
            found.get("trap_defensible"), found.get("ambiguous"), len(found.get("tells") or []),
            found.get("hint_ok"), found.get("unaided_success"))) + " |")
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("run", "report"))
    parser.add_argument("--families", default=",".join(families2.PROBES))
    parser.add_argument("--model", default="terra")
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args(argv)
    if args.command == "run":
        chosen = [families2.get(name) for name in args.families.split(",")]
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            for record in pool.map(lambda family: review(family, model=args.model), chosen):
                verdict = (record["review"] or {}).get("verdict", "no review")
                sys.stdout.write(f"{record['family']:<20} {record['status']:<10} {record['seconds']:>7}s "
                                 f"blind={record['blind_outcomes']} verdict={verdict}\n")
                sys.stdout.flush()
    sys.stdout.write(report())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
