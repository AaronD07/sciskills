import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


astro = load("astro_scan", "packs/astro/skills/astro-pitfalls/scripts/astro_scan.py")
climate = load("climate_scan", "packs/climate/skills/climate-pitfalls/scripts/climate_scan.py")


def rules(module, source):
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "code.py"
        path.write_text(source)
        return [f["rule"] for f in module.scan(path)[0]]


class AstroScanTests(unittest.TestCase):
    def test_flags_slips_and_passes_correct_code(self):
        source = "\n".join([
            "import numpy as np",
            "mag = -2.5 * np.log(flux / flux0)",
            "mag_ok = -2.5 * np.log10(flux / flux0)",
            "mjd = jd - 2400000.5",
            "ra_degrees = ra * 15",
            "ra_ok = ra_hours * 15",
            "x = np.cos(dec_deg)",
            "y = np.cos(np.deg2rad(dec_deg))",
            "sep = dec_sep * 3600",
        ])
        self.assertEqual(rules(astro, source), ["magnitude-ln", "jd-offset", "ra-hours", "trig-degrees", "arcsec-factor"])


class ClimateScanTests(unittest.TestCase):
    def test_flags_slips_and_passes_correct_code(self):
        source = "\n".join([
            "import numpy as np",
            "gm = ds.tas.mean(dim=['lat', 'lon'])",
            "gm_ok = ds.tas.weighted(np.cos(np.deg2rad(ds.lat))).mean(dim=['lat', 'lon'])",
            "zonal = ds.tas.mean(dim='lon')",
            "pr_mm = ds.pr * 86400",
            "lon2 = (ds.lon + 180) % 360 - 180",
            "tc = tas - 273.15",
            "bad = sst[sst > -999]",
            "seconds = n_days * 86400",
        ])
        self.assertEqual(rules(climate, source),
                         ["unweighted-mean", "precip-factor", "longitude-wrap", "kelvin-offset", "fill-as-data"])


if __name__ == "__main__":
    unittest.main()
