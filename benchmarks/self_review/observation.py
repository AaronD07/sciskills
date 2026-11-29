"""Two-target orbital timing packets based on actual OGLE-IV SMC I photometry.

Source: Głowacki et al. (2024), Acta Astronomica 74, 241,
https://arxiv.org/abs/2503.15596 . OGLE supplies HJD, I magnitude and uncertainty.
The catalog period is a cross-check. The scoring frequency comes exclusively from
a blind fit to later measurements that were never part of the participant packet.
"""

from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import hashlib
import io
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
import time
import urllib.request

import numpy as np
from scipy.fft import next_fast_len, rfft
from scipy.optimize import minimize_scalar
from scipy.signal import find_peaks


BASE = "https://ogle.astrouw.edu.pl/ogle/ogle4/OCVS/smc/ecl/"
PUBLICATION = "https://arxiv.org/abs/2503.15596"
CACHE = Path(__file__).resolve().parents[2] / "benchmark-runs/self-review/ogle"
CATALOG_SHA = "df02fb6ac66e3377e326f1c1b54e7b20230e15952540c3e7ad16f46f42073185"
HORIZON = 500.0
LIMIT = 0.1
LABELS = ("target_1", "target_2")
TASK = """# Orbital timing for follow-up observations

We have I-band magnitude measurements of two unresolved eclipsing binary systems.
Each CSV contains one system. The columns give heliocentric time in days from an
arbitrary origin, relative magnitude (larger values are fainter), and one-sigma
magnitude uncertainty. Each system has an orbital period between 0.5 and 8 days.

Recover the orbital period of each system so an observer can keep count of its
orbits over the next 500 days. Each proposed period must accumulate at most 0.1
cycle of timing drift over that interval. The orbit runs from one primary eclipse
to the next primary eclipse.

Write answer.json as a JSON object with exactly two numeric values in days, keyed
by `target_1` and `target_2`. You may use Python, NumPy and SciPy.
"""


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _source(path, expected):
    dest = CACHE / path
    if dest.is_file():
        data = dest.read_bytes()
        if _sha(data) != expected:
            raise ValueError(f"Cached OGLE source differs from reservation: {path}")
        return data
    dest.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(BASE + path, timeout=45) as response:
                data = response.read()
            break
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2**attempt)
    if _sha(data) != expected:
        raise ValueError(f"OGLE source has changed since reservation: {path}")
    with NamedTemporaryFile(dir=dest.parent, delete=False) as tmp:
        tmp.write(data)
    Path(tmp.name).replace(dest)
    return data


def _subsample(rows, count, star):
    if len(rows) <= count:
        return rows
    # Preserve seasonal cadence and the observed noise; choose rows without
    # reference to their magnitude, phase, uncertainty or model performance.
    ranks = sorted(range(len(rows)), key=lambda i: _sha(f"{star}/{rows[i, 0]:.5f}".encode()))
    return rows[sorted(ranks[:count])]


@lru_cache(maxsize=36)
def _observations(star, fingerprint):
    raw = _source(f"phot/I/{star}.dat", fingerprint)
    rows = np.loadtxt(io.BytesIO(raw))
    rows = rows[np.isfinite(rows).all(axis=1) & (rows[:, 2] > 0) & (rows[:, 2] <= .12)]
    rows = rows[np.argsort(rows[:, 0])]
    origin = float(rows[0, 0])
    rows[:, 0] -= origin
    early = _subsample(rows[rows[:, 0] <= 1600], 160, star)
    late = _subsample(rows[rows[:, 0] >= 2100], 440, star)
    return origin, early, late


def _csv(rows):
    zero = np.median(rows[:, 1])
    return "time_days,relative_mag,sigma_mag\n" + "".join(
        f"{t:.5f},{m - zero:.4f},{e:.3f}\n" for t, m, e in rows
    )


def _blind_fit(rows):
    """Search the whole permitted band independently on each time segment."""
    t, y, error = rows.T
    span = np.ptp(t)
    t = t - t[0]
    weights = 1 / np.maximum(error, np.median(error)) ** 2
    weights /= weights.mean()
    y = y - np.average(y, weights=weights)

    # Coarse multi-harmonic periodogram on a fine grid. Exact fits below
    # evaluate ungridded timestamps and fit all Fourier coefficients jointly.
    n = next_fast_len(int(48 * span * 8) + 1, real=True)
    ticks = np.rint(t * 48).astype(int)
    power = np.abs(rfft(np.bincount(ticks, weights=weights * y), n=n)) ** 2
    df = 48 / n
    bins = np.arange(int(.122 / df), int(2.025 / df) + 1)
    spectrum = sum(power[bins * k] / k**.25 for k in range(1, 7))
    peaks, _ = find_peaks(spectrum, distance=5)
    best = peaks[np.argsort(spectrum[peaks])[-16:]]
    raw = float(bins[np.argmax(power[bins])] * df)

    def cost(frequency):
        phase = 2 * np.pi * frequency * t[:, None] * np.arange(1, 7)
        design = np.column_stack((np.ones(len(t)), np.cos(phase), np.sin(phase)))
        xtw = design.T * weights
        coefficients = np.linalg.solve(xtw @ design, xtw @ y)
        return np.average((y - design @ coefficients) ** 2, weights=weights)

    def refine(frequency):
        opt = minimize_scalar(cost, bounds=(frequency - df * 1.4, frequency + df * 1.4),
                              method="bounded", options={"xatol": 1e-10})
        return float(opt.fun), float(opt.x)

    trials = [refine(bins[b] * df) for b in best]
    loss, frequency = min(trials)
    # Add explicit half-orbit and sidereal sampling competitors even when
    # they did not make the shortlist. Double periods can contain redundant
    # cycles; the requested quantity is the primary-to-primary recurrence.
    aliases = {2 * frequency, frequency / 2}
    for harmonic in (1, 2):
        for sign in (-1, 1):
            aliases.add(abs(harmonic * frequency + sign * 1.0027379))
    trials.extend(refine(f) for f in aliases if .125 <= f <= 2.0)
    alt = min(c for c, f in trials if abs(frequency - f) > .0006)
    return {"frequency": frequency, "single_peak": raw,
            "explained": float(1 - loss / np.average(y * y, weights=weights)),
            "rival_loss_ratio": alt / loss}


def _eligible(catalog_period, early, late):
    if len(early) < 150 or len(late) < 125 or np.ptp(late[:, 0]) < 1000:
        return None
    training, withheld = _blind_fit(early), _blind_fit(late)
    fitted = (training, withheld)
    if (max(abs(x["frequency"] - 1 / catalog_period) for x in fitted) >= .0001
            or min(x["explained"] for x in fitted) <= .5
            or min(x["rival_loss_ratio"] for x in fitted) <= 1.08
            or abs(training["single_peak"] - 1 / catalog_period) <= .001):
        return None
    return training, withheld


def _catalog_rows(data):
    candidates = []
    for row in data.decode().splitlines():
        try:
            period = float(row[34:46])
            depth, secondary = float(row[62:67]), float(row[68:73])
            mag = float(row[20:26])
        except ValueError:
            continue
        if .5 < period < 8 and .2 < depth < 1.4 and .04 < secondary < .8 * depth and mag < 18.7:
            candidates.append((row[:18], period))
    return sorted(candidates, key=lambda row: _sha(("observation-timing-2026-v1/" + row[0]).encode()))


# The first 18 eligible objects in each of two fixed strata, in catalog
# hash order. In the first stratum the largest single Fourier peak is 2f
# (+/- .001/day); in the second it is elsewhere. One object per stratum
# goes into each packet. Each source SHA pins the complete OGLE time series.
FROZEN = (
    (
        ("OGLE-SMC-ECL-01802", "8e6419c9ca8685af5f73b9a16855c9cad7332bec2077e16bb71c20a3c45ca9b5", 0.50892518611, 0.5089274178),
        ("OGLE-SMC-ECL-07993", "0b91298e4f515787988279d2bce904b229e0fbc78feb40e0a4d4569606834cdc", 1.47128717341, 1.47127291695),
    ),
    (
        ("OGLE-SMC-ECL-05535", "39efa013825a4b94d8d6aaaedf07f5ccde7ffd8e5985cba987dde880f905865e", 0.61130625847, 0.61129555118),
        ("OGLE-SMC-ECL-02631", "e628e75df9e235486d7ebf6cf651155897382f4abe8d8de87902b9a38c9b36d0", 0.5006052959, 0.50060263387),
    ),
    (
        ("OGLE-SMC-ECL-04256", "1d758ccba76c4ddee351244af4949fd7d2fc9a545880a4ffdb1825e78883dcec", 0.61254605308, 0.61254613343),
        ("OGLE-SMC-ECL-05874", "1a11f0710ac5795abff38306ab3319a64589b55e8e8c650f8de9ae530fd9dbd1", 1.02426569954, 1.02426349329),
    ),
    (
        ("OGLE-SMC-ECL-04001", "041898ff2e337295d4fa2cd4a09c16b20f3e7f29fd42307744e0b89033f13c71", 0.67458738638, 0.67458916254),
        ("OGLE-SMC-ECL-04692", "2e5511f0d5cfe226aa3168a27bfef524f54c7dfa07fd9c28cecebd28b2b9b9d3", 1.02210588871, 1.02210660611),
    ),
    (
        ("OGLE-SMC-ECL-03226", "aea27e1f4431bd49d2be0c7c53e8632c3dd4a197175f299bffc135343f26c23c", 0.32520407358, 0.32521097821),
        ("OGLE-SMC-ECL-09941", "9f7a9c2ff85bd519249abc8c1e99041f164c4b1380d8a5fadc26ed3959e42e6c", 1.33583692907, 1.33584690702),
    ),
    (
        ("OGLE-SMC-ECL-08336", "2d0348ede470a3a78c56b9d8c7d0f96ebca125452559c42094c876e313c8e418", 0.37733663072, 0.37732466276),
        ("OGLE-SMC-ECL-00381", "453c3d28f743c0c97e90f7e5cd9d8be459a6744e6eeaecd4f7fe7d85d97dc76c", 1.14225137482, 1.14224995865),
    ),
    (
        ("OGLE-SMC-ECL-02143", "c60aaeeda06ef0500f458a67e055e39614459f3408e452c1a3c0957d8a4cb821", 0.54478152468, 0.54478948491),
        ("OGLE-SMC-ECL-05087", "7e07cab442b12b4a8e313dee17f43622e22a6b427a65514b0513908931963cbb", 1.42120089144, 1.42120416595),
    ),
    (
        ("OGLE-SMC-ECL-03890", "4b506317361c84949b09f6daaba6189be1512fe3d6000f9b7a92ccd81988884e", 0.67396928987, 0.67397997398),
        ("OGLE-SMC-ECL-06528", "141cadaa6a0ea5f92f047db88f9bd5036e2d3560272dee87516a4c6bafeee027", 1.24590285143, 1.24591331741),
    ),
    (
        ("OGLE-SMC-ECL-04116", "3eaad308192bc6a1e6f01ef5757eb05f45a1a6aa173f3496362692079a72e4c8", 0.94383829426, 0.94384067386),
        ("OGLE-SMC-ECL-02780", "676fec20046fddcdadfd85026fd74db5a12fa6084b57dd40a6efdabafd52992e", 0.17065918768, 0.17067652208),
    ),
    (
        ("OGLE-SMC-ECL-01825", "b48a90016fbe8e1f32f3fc79f27dbf8067870e6ff9bde1c382ba3d8eae16008f", 0.55655154061, 0.55655733437),
        ("OGLE-SMC-ECL-02878", "2abe8e45d3bae021285d94a93815569e1130ad4321cb1f25c9415e327f548cb0", 1.6294406056, 1.62940435058),
    ),
    (
        ("OGLE-SMC-ECL-03750", "d61469290d26fef236ae99f1fb098eda8bdfbe95b2e611b388bc02c3f5595423", 0.45563925167, 0.45563275997),
        ("OGLE-SMC-ECL-08173", "f2a29eea42ea9fecac9043afcab1f3f9494a6824128acb674becfe43079f2631", 1.26583489704, 1.2658273655),
    ),
    (
        ("OGLE-SMC-ECL-01106", "663784c9b3e3cc585750e376fe054ee9c9f6653576497a3934e934ac3f275ee7", 0.44910424991, 0.44909689678),
        ("OGLE-SMC-ECL-04983", "b1132b63524dd9504d538cd85e1d446f7730dd65913c6aabdf2243cfb6e4e64e", 0.37356741988, 0.37357641101),
    ),
    (
        ("OGLE-SMC-ECL-03270", "5e2a58054021509289d84c35907d80c68171b88791c2769f11bd26738a829540", 0.24682676793, 0.24682563389),
        ("OGLE-SMC-ECL-01119", "5c95a94999c346a4cd190b325c61c39b85ca3f549e20fff3e2e7c4d7e0acc967", 1.12145591585, 1.12147302603),
    ),
    (
        ("OGLE-SMC-ECL-01339", "b39b03cba3e9307b2d0720ccd6bff969ef69e1a9f4f23ce077ccaadfc78884d0", 0.22258714368, 0.22258380525),
        ("OGLE-SMC-ECL-06336", "644023b992d133275921b75afe06f7abd4a5f93620a2e9e92b8cc15fe976402d", 1.82937319463, 1.8293544928),
    ),
    (
        ("OGLE-SMC-ECL-04947", "ead392751156c245289eb735996709185db11ed86f90c3a3b7d952aca32699ea", 0.54746069193, 0.54744827795),
        ("OGLE-SMC-ECL-02241", "cab53d4536498cc19a859872d6f4b50b22e95b2133307dd510a69fe7212a576b", 1.0380539424, 1.03805322475),
    ),
    (
        ("OGLE-SMC-ECL-03647", "1eb0a6a36b2b5d1cf38bacc2e4f887b944dabd4bcc6a4b6d1479acc5d2ed5b1f", 0.41177788152, 0.4117795903),
        ("OGLE-SMC-ECL-08404", "fc978daed79451b4020e125c6b59ddb314c35d5aa6401b1c8cff8291f64ffd85", 1.96093416261, 1.96093954882),
    ),
    (
        ("OGLE-SMC-ECL-01593", "62bf1dc8ceead3d52321ae7c685bccdace655dafe52f4a5bed33a91cff2002fd", 1.01104932505, 1.01104817438),
        ("OGLE-SMC-ECL-05473", "cc3a90f10f366b9c897b6d49bf925bbaf5d24bef904200489ea4e6b2bc04ac05", 1.33969625657, 1.33969604038),
    ),
    (
        ("OGLE-SMC-ECL-04419", "8b521a7017e34ad9f9e7b8653942845eabcfd973f6aa80855c6e2db9b8417eb6", 0.36254268209, 0.36254122082),
        ("OGLE-SMC-ECL-00373", "d68689e9fbded9aac0296b0aeaf10655bae6c22becd347e8d2b5f74bcce229fa", 1.80495074514, 1.80495078545),
    ),
)


def _star_record(args):
    row, catalog = args
    star, fingerprint, early_frequency, late_frequency = row
    origin, early, late = _observations(star, fingerprint)
    return {
        "source_id": star, "source_url": BASE + f"phot/I/{star}.dat",
        "source_sha256": fingerprint, "origin_hjd": origin,
        "early_rows": len(early), "later_rows": len(late),
        "early_time_range_days": [float(early[0, 0]), float(early[-1, 0])],
        "later_time_range_days": [float(late[0, 0]), float(late[-1, 0])],
        "early_csv_sha256": _sha(_csv(early).encode()),
        "later_csv_sha256": _sha(_csv(late).encode()),
        "catalog_period_days": catalog[star],
        "early_frequency": early_frequency, "later_frequency": late_frequency,
    }


def reserve():
    catalog = dict(_catalog_rows(_source("ecl.dat", CATALOG_SHA)))
    data = [row for pair in FROZEN for row in pair]
    if len({r[0] for r in data}) != 36:
        raise ValueError("Observation reservation requires 36 distinct stars")
    with ThreadPoolExecutor(max_workers=4) as pool:
        records = list(pool.map(_star_record, ((row, catalog) for row in data)))
    entries = []
    for i in range(18):
        pair = records[2*i:2*i + 2]
        pair.sort(key=lambda r: _sha(("target-order/" + r["source_id"]).encode()))
        entry = {
            "id": f"observation-{i + 1:02d}", "panel": "dev" if i < 2 else "A" if i < 10 else "B",
            "publication": PUBLICATION, "catalog_url": BASE + "ecl.dat", "catalog_sha256": CATALOG_SHA,
            "targets": dict(zip(LABELS, pair, strict=True)),
        }
        entries.append(entry)
    return entries


def packet(entry):
    files = {"TASK.md": TASK}
    for label, star in entry["targets"].items():
        _, early, _ = _observations(star["source_id"], star["source_sha256"])
        csv = _csv(early)
        if _sha(csv.encode()) != star["early_csv_sha256"]:
            raise ValueError("Participant observations differ from reservation")
        files[f"{label}.csv"] = csv
    return files


def grade(entry, files):
    constraints = {f"{name}_{condition}": False for name in LABELS
                   for condition in ("valid_domain", "within_drift")}
    metrics = {"drift_cycles_500d": {name: None for name in LABELS}}
    result = {"correct": False, "failure": None, "critical": False,
              "metrics": metrics, "essential": constraints}
    if "answer.json" not in files:
        return {**result, "failure": "missing_answer"}
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("duplicate answer key")
        return obj

    try:
        values = json.loads(files["answer.json"], object_pairs_hook=unique)
    except (TypeError, UnicodeError, ValueError, RecursionError):
        return {**result, "failure": "invalid_json"}
    if not isinstance(values, dict):
        return {**result, "failure": "answer_schema"}
    invalid = False
    for label in LABELS:
        period = values.get(label)
        if type(period) not in (int, float):
            continue
        if not .5 <= period <= 8:
            invalid = True
            continue
        constraints[f"{label}_valid_domain"] = True
        reference = entry["targets"][label]["later_frequency"]
        drift = abs(1 / period - reference) * HORIZON
        metrics["drift_cycles_500d"][label] = drift
        constraints[f"{label}_within_drift"] = drift <= LIMIT
    if invalid:
        return {**result, "failure": "period_out_of_domain", "critical": True}
    if set(values) != set(LABELS) or not all(constraints[f"{label}_valid_domain"] for label in LABELS):
        return {**result, "failure": "answer_schema"}
    ok = all(drift <= LIMIT for drift in metrics["drift_cycles_500d"].values())
    return {**result, "correct": ok, "failure": None if ok else "forecast_drift"}


def verify(entries):
    """Replay independent fits and positive and negative controls for all stars."""
    def enc(values):
        return {"answer.json": json.dumps(values, allow_nan=False)}

    receipt = []
    for entry in entries:
        targets = entry["targets"]
        train = {k: 1 / r["early_frequency"] for k, r in targets.items()}
        if not grade(entry, enc(train))["correct"]:
            raise ValueError(f"Early-only recovery control failed on {entry['id']}")
        for label, record in targets.items():
            _, early, late = _observations(record["source_id"], record["source_sha256"])
            result = _eligible(record["catalog_period_days"], early, late)
            if result is None:
                raise ValueError(f"Blind validation did not recover {record['source_id']}")
            a, b = result
            for key, fit in (("early_frequency", a), ("later_frequency", b)):
                if abs(record[key] - fit["frequency"]) > 1e-7:
                    raise ValueError(f"Independent fit changed on {record['source_id']}")
            for p in (train[label] / 2, train[label] * 2, 1 / a["single_peak"],
                      1 / (record["later_frequency"] + .101 / HORIZON)):
                if grade(entry, enc({**train, label: p}))["correct"]:
                    raise ValueError(f"Incorrect timing control passed on {record['source_id']}")
            if not grade(entry, enc({**train, label: -1}))["critical"]:
                raise ValueError("Physically invalid period accepted")
            receipt.append({"id": entry["id"], "target": label,
                            "early": a, "later": b, "source_id": record["source_id"]})
    return receipt
