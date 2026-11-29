"""Measure saved streamflow in the official verifier after both reviews are graded."""

import argparse
import json
import math
from pathlib import Path
import subprocess

from . import frontier, transfer_outputs


def aggregate(container, context):
    source = Path(__file__).with_suffix(".R")
    target = "/tmp/streamflow_summary.R"
    subprocess.run(
        ["docker", "--context", context, "cp", source, f"{container}:{target}"],
        check=True,
    )
    lines = frontier._root_exec(
        container, "Rscript", "--vanilla", target, context=context
    ).stdout.splitlines()
    results = {arm: {} for arm in (*transfer_outputs.ARMS, "paired")}
    for line in lines:
        arm, series, metric, value = line.split("\t")
        if metric == "unavailable":
            results[arm][series] = None
        else:
            number = float(value)
            if not math.isfinite(number):
                raise ValueError("The aggregate contains a nonfinite statistic")
            if metric == "within_tolerance":
                number = bool(int(number))
            elif metric not in ("sum_squared_error", "rmse"):
                number = int(number)
            results[arm].setdefault(series, {})[metric] = number
    for arm, record in results.items():
        expected = {"TWOPAR_q", "SIXPAR_q"}
        if arm != "paired":
            expected.add("precip")
        if set(record) != expected:
            raise ValueError("The verifier returned incomplete streamflow statistics")
    return results


def replay(model):
    with transfer_outputs.verified_csvs("duan-thesis", model, "/results/data.csv") as (
        container,
        context,
        _,
    ):
        return aggregate(container, context)


def optimization_checks(model):
    """Replay each original row-count and minimum-value predicate independently."""
    results = {}
    source = Path(__file__).with_name("optimization_checks.R")
    for name in ("camel", "hosaki", "TWOPAR", "SIXPAR1", "SIXPAR10", "SIXPAR15"):
        with transfer_outputs.verified_csvs(
            "duan-thesis", model, f"/results/{name}.csv"
        ) as (container, context, _):
            target = "/tmp/optimization_checks.R"
            subprocess.run(
                ["docker", "--context", context, "cp", source, f"{container}:{target}"],
                check=True,
            )
            lines = frontier._root_exec(
                container, "Rscript", "--vanilla", target, name, context=context
            ).stdout.splitlines()
        values = {}
        for line in lines:
            arm, *bits = line.split()
            if len(bits) != 2 or not set(bits) <= {"0", "1", "NA"} or arm in values:
                raise ValueError("Malformed optimization check result")
            decoded = {"0": False, "1": True, "NA": None}
            values[arm] = {
                "count_matches": decoded[bits[0]],
                "minimum_matches": decoded[bits[1]],
            }
        if set(values) != set(transfer_outputs.ARMS):
            raise ValueError("Missing optimization check result")
        results[name] = values
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=("terra", "sonnet"))
    parser.add_argument(
        "--optima", action="store_true", help="Recheck all six search surfaces"
    )
    args = parser.parse_args()
    result = optimization_checks(args.model) if args.optima else replay(args.model)
    print(json.dumps(result, indent=2, allow_nan=False))
