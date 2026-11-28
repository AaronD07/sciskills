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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=("terra", "sonnet"))
    print(json.dumps(replay(parser.parse_args().model), indent=2, allow_nan=False))
