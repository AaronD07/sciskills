"""Check that a person understands what code does: predict, then run.

    python3 teachback.py make analysis.py:growth_rate --case '[[[0, 0.06], [15, 0.08]]]' --note "two points" \
        --case ... --out quiz.json
    python3 teachback.py ask quiz.json                    # interactive: type predictions, see answers
    python3 teachback.py check quiz.json --predictions predictions.json --record record.md

make runs the function on each case and stores the answers in quiz.json (the
questions print without them). ask shows one case at a time, takes the person's
prediction, then reveals the answer. check compares a file of predictions
non-interactively. A prediction that misses is a "surprise": either the person's
mental model or the code is wrong, and both are worth finding out before
results are published. Numbers match within --rtol (default 5%). The record
lists every surprise for the lab notebook. Standard library only.
"""
import argparse
import importlib.util
import json
import math
from pathlib import Path
import sys


def load_function(spec):
    path, _, name = spec.rpartition(":")
    module_spec = importlib.util.spec_from_file_location(Path(path).stem, path)
    if not path or module_spec is None:
        raise ValueError("give the function as path/to/file.py:function_name")
    module = importlib.util.module_from_spec(module_spec)
    sys.path.insert(0, str(Path(path).resolve().parent))
    module_spec.loader.exec_module(module)
    function = getattr(module, name, None)
    if not callable(function):
        raise ValueError(f"{path} has no function {name}")
    return function


def plain(value):
    if isinstance(value, float) and not math.isfinite(value):
        return repr(value)
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (int, float, str, bool)) or value is None:
        return value
    return repr(value)


def make(spec, cases, notes, out):
    function = load_function(spec)
    questions = []
    for i, args in enumerate(cases):
        try:
            answer = {"value": plain(function(*args))}
        except Exception as exc:  # raising is a behaviour worth predicting too
            answer = {"raises": type(exc).__name__, "message": str(exc)[:200]}
        questions.append({"case": i + 1, "args": plain(args), "note": notes[i] if i < len(notes) else "",
                          "answer": answer})
    Path(out).write_text(json.dumps({"function": spec, "questions": questions}, indent=2) + "\n", encoding="utf-8")
    return questions


def matches(prediction, answer, rtol):
    if "raises" in answer:
        return isinstance(prediction, str) and prediction.strip().lower() in {
            answer["raises"].lower(), "error", "raises", "exception", f"raises {answer['raises'].lower()}"}
    value = answer["value"]
    if isinstance(value, bool) or isinstance(prediction, bool):
        return prediction == value
    if isinstance(value, (int, float)) and isinstance(prediction, (int, float)):
        if value == 0:
            return abs(prediction) <= rtol
        return abs(prediction - value) <= rtol * abs(value)
    if isinstance(value, list) and isinstance(prediction, list) and len(value) == len(prediction):
        return all(matches(p, {"value": v}, rtol) for p, v in zip(prediction, value))
    if value is None:
        return prediction is None or (isinstance(prediction, str) and prediction.strip().lower() in {"none", "null"})
    return prediction == value


def parse_prediction(text):
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def describe(answer):
    return f"raises {answer['raises']}" if "raises" in answer else json.dumps(answer["value"])


def check(quiz, predictions, rtol):
    results = []
    for q in quiz["questions"]:
        key = str(q["case"])
        if key not in predictions:
            results.append({**q, "prediction": None, "matched": None})
            continue
        results.append({**q, "prediction": predictions[key], "matched": matches(predictions[key], q["answer"], rtol)})
    return results


def record(quiz, results, rtol):
    answered = [r for r in results if r["matched"] is not None]
    surprises = [r for r in answered if not r["matched"]]
    lines = [f"# Teach-back record: `{quiz['function']}`", "",
             f"{len(answered)} predictions, {len(answered) - len(surprises)} matched (numbers within {rtol:.0%}), "
             f"{len(surprises)} surprises.", ""]
    for r in results:
        mark = "unanswered" if r["matched"] is None else "matched" if r["matched"] else "SURPRISE"
        lines.append(f"- Case {r['case']} {r['note'] and '(' + r['note'] + ') '}with arguments `{json.dumps(r['args'])}`: "
                     f"predicted `{json.dumps(r['prediction'])}`, code gives `{describe(r['answer'])}`: **{mark}**")
    if surprises:
        lines += ["", "For each surprise, decide: was the prediction wrong (update your understanding and note why), "
                      "or is the code wrong (open an issue, add a test)?"]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    m = sub.add_parser("make")
    m.add_argument("function")
    m.add_argument("--case", action="append", required=True, help="JSON list of positional arguments")
    m.add_argument("--note", action="append", default=[], help="what the case probes, one per --case")
    m.add_argument("--out", type=Path, required=True)
    a = sub.add_parser("ask")
    a.add_argument("quiz", type=Path)
    a.add_argument("--rtol", type=float, default=0.05)
    a.add_argument("--record", type=Path)
    c = sub.add_parser("check")
    c.add_argument("quiz", type=Path)
    c.add_argument("--predictions", type=Path, required=True, help='JSON object: {"1": prediction, ...}')
    c.add_argument("--rtol", type=float, default=0.05)
    c.add_argument("--record", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "make":
            cases = [json.loads(c) for c in args.case]
            if not all(isinstance(c, list) for c in cases):
                parser.error("each --case must be a JSON list of positional arguments")
            questions = make(args.function, cases, args.note, args.out)
            print(f"Wrote {len(questions)} questions to {args.out}. Ask the researcher to predict before revealing:")
            for q in questions:
                print(f"  {q['case']}. {args.function.split(':')[-1]}(*{json.dumps(q['args'])})"
                      + (f"   # {q['note']}" if q["note"] else ""))
            return 0
        quiz = json.loads(args.quiz.read_text(encoding="utf-8"))
        if args.command == "ask":
            predictions = {}
            name = quiz["function"].split(":")[-1]
            for q in quiz["questions"]:
                print(f"\nCase {q['case']}{': ' + q['note'] if q['note'] else ''}\n  {name}(*{json.dumps(q['args'])})")
                predictions[str(q["case"])] = parse_prediction(input("  Your prediction (a value, or 'raises'): "))
                print(f"  Code gives: {describe(q['answer'])}")
            results = check(quiz, predictions, args.rtol)
        else:
            results = check(quiz, json.loads(args.predictions.read_text(encoding="utf-8")), args.rtol)
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    text = record(quiz, results, args.rtol)
    if args.record:
        args.record.write_text(text + "\n", encoding="utf-8")
    print("\n" + text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
