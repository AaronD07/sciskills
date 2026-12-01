"""Render the weather page's two figures in the site's palette (needs matplotlib).

    python3 notebooks/instructor/make_site_figures.py
"""
import importlib.util
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "website/assets"
COLORS = {"COAST-01": "#185d53", "RIDGE-03": "#305581", "VALLEY-02": "#a1482c"}
INK, MUTED, GRID = "#192727", "#50615f", "#e2eae7"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


prep = _load("weather_prep", ROOT / "notebooks/weather_prep.py")


def _axes():
    fig, ax = plt.subplots(figsize=(10.5, 4.65), dpi=150)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=11)
    ax.grid(axis="y", color=GRID)
    ax.set_axisbelow(True)
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_minor_locator(mdates.DayLocator(bymonthday=15))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    ax.set_ylabel("Daily maximum (°C)", color=INK, fontsize=12)
    ax.axhline(30, color=MUTED, linestyle="--", linewidth=1)
    ax.annotate("Hot day: 30 °C", (1, 30), xycoords=("axes fraction", "data"), xytext=(0, 4),
                textcoords="offset points", ha="right", va="bottom", color=MUTED, fontsize=10)
    return fig, ax


def _finish(fig, ax, name):
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=3, frameon=False, fontsize=11,
              labelcolor=INK)
    fig.tight_layout()
    fig.savefig(ASSETS / name)
    plt.close(fig)


def main():
    data = ROOT / "notebooks/data"
    fig, ax = _axes()
    for site, days in sorted(prep.daily_max(prep.load_all(data)).items()):
        dates = sorted(days)
        ax.plot(dates, [days[d] for d in dates], color=COLORS[site], linewidth=2, label=site)
    _finish(fig, ax, "weather-first.png")

    hourly = prep.load_all(data, to_celsius=lambda f: (f - 32) * 5 / 9)
    temps = {}
    for r in hourly:
        temps.setdefault(r["site"], {}).setdefault(r["time"].date(), []).append(r["temp_c"])
    dates = sorted({d for site in temps.values() for d in site})
    daily = {s: {d: max(v[d]) if len(v.get(d, [])) >= 20 else None for d in dates} for s, v in temps.items()}
    fig, ax = _axes()
    for d in dates:
        if any(daily[s][d] is None for s in daily):
            x = mdates.date2num(d)
            ax.axvspan(x - 0.5, x + 0.5, color=GRID, linewidth=0)
    for site in sorted(daily):
        ax.plot(dates, [daily[site][d] for d in dates], color=COLORS[site], linewidth=2, label=site)
    _finish(fig, ax, "weather-checked.png")


if __name__ == "__main__":
    main()
