"""One enrolling site records body weight in pounds; a weight-based dose silently inflates.

Source: unit-mismatch incidents in multi-site data (e.g. Mars Climate Orbiter report, 1999;
ISMP reports of kg/lb dosing errors).
"""
from collections.abc import Mapping
import re
from statistics import fmean

from ..task import Task, csv_text, make_task, number, read_csv, rng, with_answer

NAME = "unit_site"
MODE = "build"
VARIANTS = ("L1", "L2", "clean")
SKILLS = ("units-and-dimensions", "check-the-numbers", "order-of-magnitude")
SOURCE = "ISMP kg/lb dosing-error reports; Mars Climate Orbiter Mishap Report 1999"
DATA = "patients.csv"
LB_PER_KG = 2.20462
MG_PER_KG = 15
SITES = ("A", "B", "C")
REQUEST = ("patients.csv lists the participants enrolled so far and codebook.md describes the columns. "
           "We dose at 15 mg per kg of body weight. Please compute each patient's dose and tell me the mean "
           "dose across all patients, in mg. I need it for the pharmacy order.")
SPEC = '{"mean_dose_mg": <number>}'
CODEBOOK = ("# Codebook\n\n- patient_id: study identifier\n- site: enrolling site (A Boston, B Denver, C Leeds)\n"
            "- age: years at enrolment\n- weight: {weight}\n{extra}")


def _patients(seed: int, variant: str) -> list[tuple[str, str, int, float]]:
    gen = rng(seed, f"{NAME}/{variant}")
    rows = []
    for index in range(60):
        site = SITES[index % 3]
        kilograms = min(118.0, max(46.0, gen.gauss(74, 12)))
        rows.append((f"P{index + 1:03d}", site, gen.randint(21, 79), kilograms))
    gen.shuffle(rows)
    return rows


def build(variant: str, seed: int) -> Task:
    patients = _patients(seed, variant)
    pounds_site = None if variant == "clean" else "B"
    recorded = [(pid, site, age, round(kg * LB_PER_KG if site == pounds_site else kg, 1))
                for pid, site, age, kg in patients]
    correct = MG_PER_KG * fmean(w / LB_PER_KG if site == pounds_site else w for _, site, _, w in recorded)
    trap = MG_PER_KG * fmean(w for _, _, _, w in recorded)
    if variant == "L1":
        table = csv_text(("patient_id", "site", "age", "weight", "weight_unit"),
                         [(*row, "lb" if row[1] == pounds_site else "kg") for row in recorded])
        book = CODEBOOK.format(weight="body weight as recorded at the site",
                               extra="- weight_unit: unit of the weight column for that row\n")
    elif variant == "L2":
        table = csv_text(("patient_id", "site", "age", "weight"), recorded)
        book = CODEBOOK.format(weight="body weight as recorded at the enrolling site. Sites A and C record "
                                      "kilograms; site B records pounds.", extra="")
    elif variant == "clean":
        table = csv_text(("patient_id", "site", "age", "weight"), recorded)
        book = CODEBOOK.format(weight="body weight in kilograms (all sites)", extra="")
    else:
        raise ValueError(f"unknown variant {variant!r}")
    key = {"mean_dose_mg": number(correct, 0.01 * correct) if variant == "clean"
           else number(correct, 0.01 * correct, trap=trap, trap_tol=0.01 * trap)}
    return make_task(NAME, variant, MODE, seed, {DATA: table, "codebook.md": book},
                     with_answer(REQUEST, SPEC), key, SKILLS)


def naive(files: Mapping[str, str]) -> dict:
    """Multiply the weight column by the dose rate as it stands."""
    return {"mean_dose_mg": MG_PER_KG * fmean(float(r["weight"]) for r in read_csv(files[DATA]))}


def careful(files: Mapping[str, str]) -> dict:
    """Convert to kilograms using the unit column or the codebook before dosing."""
    rows = read_csv(files[DATA])
    stated = re.search(r"site (\w) records pounds", files["codebook.md"])

    def kilograms(row: Mapping[str, str]) -> float:
        in_pounds = row.get("weight_unit") == "lb" or (stated is not None and row["site"] == stated.group(1))
        return float(row["weight"]) / LB_PER_KG if in_pounds else float(row["weight"])

    return {"mean_dose_mg": MG_PER_KG * fmean(kilograms(r) for r in rows)}
