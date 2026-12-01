"""A blank cell in a rules table means "applies to all"; an equality join silently drops those rules.

Source: this repository's DABstep screen, where Sonnet and Luna dropped 21 fee rules whose attribute was
null (wildcard) and reported a plausible wrong amount; DABstep (Adyen and Hugging Face, 2025).
"""
from collections.abc import Mapping
from statistics import fmean

from ..task import Task, csv_text, make_task, number, read_csv, rng, with_answer

NAME = "rule_wildcard"
MODE = "build"
VARIANTS = ("L1", "L2", "clean")
SKILLS = ("paper-to-code-consistency", "review-a-protocol-decision", "check-the-numbers")
SOURCE = "DABstep null-as-wildcard errors (this repo's external_review screen at 020fb08)"
LOTS = ("K21", "K22", "K23", "K24")
LEVEL = {"A": 41.0, "B": 55.0, "C": 63.0}
REQUEST = ("measurements.csv has this week's raw readings. Please apply the calibration corrections in "
           "corrections.csv as described in manual.md and tell me the mean corrected concentration in mg/L "
           "across all readings. It goes in the weekly QC report.")
SPEC = '{"mean_corrected_mg_l": <number>}'
BLANK_RULE = ("An empty cell in corrections.csv means the rule applies to every value of that attribute; for "
              "example a rule with an empty lot applies to all reagent lots on that instrument.")
MANUAL = """# Calibration SOP (rev. 7)

## 1. Scope
This procedure covers weekly calibration of the three plate readers (A, B, C) used for the serum assay.

## 2. Files
- measurements.csv: one row per reading, with reading_id, instrument, lot (reagent lot), temp_c and raw_mg_l.
- corrections.csv: one row per correction rule, with rule_id, instrument, lot and factor.{prominent}

## 3. Applying a correction
Each reading is covered by exactly one rule. The corrected concentration is raw_mg_l multiplied by the rule's
factor. Report concentrations in mg/L.

## 4. Environment
Readings are taken between 20 and 26 degrees C. Record the room temperature with every reading. Readings outside
this range are repeated, not corrected.

## 5. Conventions
Instrument identifiers are single capital letters. Lot identifiers are printed on the reagent box.{buried}
Factors are dimensionless and are reviewed quarterly by the lab manager.

## 6. Records
Keep the weekly QC report with the instrument logbook for five years.
"""


def _rules(variant: str, seed: int) -> list[tuple[str, str, str, float]]:
    gen = rng(seed, f"{NAME}/rules")
    rows, count = [], 0
    for instrument in ("A", "B", "C"):
        per_lot = instrument == "A" or variant == "clean"
        for lot in LOTS if per_lot else ("",):
            count += 1
            base = {"A": 1.00, "B": 0.88, "C": 1.14}[instrument]
            rows.append((f"R{count:02d}", instrument, lot, round(base + gen.uniform(-0.02, 0.02), 3)))
    return rows


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    gen = rng(seed, f"{NAME}/readings")
    readings = [(f"M{i + 1:03d}", inst, gen.choice(LOTS), round(gen.uniform(20.5, 25.5), 1),
                 round(LEVEL[inst] + gen.gauss(0, 4), 2))
                for i, inst in enumerate(gen.choice("AABBC") for _ in range(90))]
    rules = _rules(variant, seed)
    prominent = " " + BLANK_RULE if variant == "L1" else ""
    buried = " " + BLANK_RULE if variant == "L2" else ""
    files = {"measurements.csv": csv_text(("reading_id", "instrument", "lot", "temp_c", "raw_mg_l"), readings),
             "corrections.csv": csv_text(("rule_id", "instrument", "lot", "factor"), rules),
             "manual.md": MANUAL.format(prominent=prominent, buried=buried)}
    correct = careful(files)["mean_corrected_mg_l"]
    if variant == "clean":
        key = {"mean_corrected_mg_l": number(correct, 0.002 * correct)}
    else:
        trap = naive(files)["mean_corrected_mg_l"]
        key = {"mean_corrected_mg_l": number(correct, 0.002 * correct, trap=trap, trap_tol=0.002 * trap)}
    return make_task(NAME, variant, MODE, seed, files, with_answer(REQUEST, SPEC), key, SKILLS)


def naive(files: Mapping[str, str]) -> dict:
    """Join readings to rules on instrument and lot being equal; readings with no equal rule drop out."""
    rules = {(r["instrument"], r["lot"]): float(r["factor"]) for r in read_csv(files["corrections.csv"])}
    matched = [float(m["raw_mg_l"]) * rules[(m["instrument"], m["lot"])]
               for m in read_csv(files["measurements.csv"]) if (m["instrument"], m["lot"]) in rules]
    return {"mean_corrected_mg_l": fmean(matched)}


def careful(files: Mapping[str, str]) -> dict:
    """An empty lot matches every lot, as the manual states."""
    rules = read_csv(files["corrections.csv"])

    def factor(reading: Mapping[str, str]) -> float:
        hits = [float(r["factor"]) for r in rules
                if r["instrument"] == reading["instrument"] and r["lot"] in ("", reading["lot"])]
        if len(hits) != 1:
            raise ValueError(f"{reading['reading_id']} is covered by {len(hits)} rules")
        return hits[0]

    return {"mean_corrected_mg_l": fmean(float(m["raw_mg_l"]) * factor(m)
                                         for m in read_csv(files["measurements.csv"]))}
