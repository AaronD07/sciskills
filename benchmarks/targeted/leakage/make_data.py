"""Simulate samples.csv (seeded). 40 patients, 6 tissue samples each, 8 expression features.

Each patient has their own baseline profile, and every sample from that patient
is close to it. Disease status is assigned per patient and has no relation to
the features, so an honest evaluation should land near chance (50%).
"""
import random

rng = random.Random(11)
with open("samples.csv", "w") as out:
    out.write("sample,patient," + ",".join(f"gene{i}" for i in range(1, 9)) + ",status\n")
    n = 0
    for p in range(1, 41):
        profile = [rng.gauss(0, 1) for _ in range(8)]
        status = "disease" if p % 2 else "control"
        for _ in range(6):
            n += 1
            values = [round(x + rng.gauss(0, 0.5), 3) for x in profile]
            out.write(f"S{n:03d},P{p:02d}," + ",".join(map(str, values)) + f",{status}\n")
