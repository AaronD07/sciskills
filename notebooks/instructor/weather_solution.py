"""Reference fills for the TODO cells of weather_visualization.ipynb, keyed by cell tag.

tests/test_weather_activity.py runs the notebook with these fills. Keep this
folder out of the learner's practice project.
"""

FIGURES = {"fig1", "fig2", "fig3", "fig4"}

FILLS = {
    "summarize": '''
def summarize(hourly):
    out = {}
    for site in SITES:
        rows = [r for r in hourly if r['site'] == site]
        per_day = defaultdict(int)
        for r in rows:
            per_day[r['time'].date()] += 1
        temps = [r['temp_c'] for r in rows]
        out[site] = {'hours': len(rows), 'first': rows[0]['time'], 'last': rows[-1]['time'],
                     'short_days': sum(n < 24 for n in per_day.values()) + len(STUDY_DATES) - len(per_day),
                     'temp_min': round(min(temps), 1), 'temp_max': round(max(temps), 1)}
    return out


summary = summarize(hourly_raw)
for site, stats in summary.items():
    print(site, stats)
''',
    "known": "KNOWN_F_TO_C = [(32, 0), (212, 100), (-40, -40), (98.6, 37)]",
    "lapse": '''
LAPSE_RATE_C_PER_KM = 6.5
expected_ridge_minus_valley = -LAPSE_RATE_C_PER_KM * (1000 - 150) / 1000
''',
    "convert": '''
def fahrenheit_to_celsius(temp_f):
    return (temp_f - 32) * 5 / 9
''',
    "fig1": '''
fig, ax = plt.subplots(figsize=(11, 2.6))
image = ax.imshow([[coverage[s][d] for d in STUDY_DATES] for s in SITES], aspect='auto',
                  cmap='viridis', vmin=0, vmax=24, interpolation='nearest')
ax.set_yticks(range(len(SITES)), SITES)
ticks = range(0, len(STUDY_DATES), 14)
ax.set_xticks(ticks, [STUDY_DATES[i].strftime('%d %b') for i in ticks])
ax.set(title='Figure 1. Hours recorded per day', xlabel='Date')
fig.colorbar(image, ax=ax, label='Hours recorded')
plt.show()
''',
    "daily": '''
MIN_HOURS = 20


def daily_max_valid(hourly, min_hours):
    temps = defaultdict(lambda: defaultdict(list))
    for r in hourly:
        temps[r['site']][r['time'].date()].append(r['temp_c'])
    return {site: {d: max(temps[site][d]) if len(temps[site][d]) >= min_hours else None
                   for d in STUDY_DATES} for site in SITES}
''',
    "jumps": '''
def sudden_changes(hourly, limit_c=4.0):
    flags = []
    for a, b in zip(hourly, hourly[1:]):
        if a['site'] == b['site'] and (b['time'] - a['time']).total_seconds() == 3600:
            change = b['temp_c'] - a['temp_c']
            if abs(change) > limit_c:
                flags.append((b['site'], b['time'], change))
    return flags
''',
    "compare": '''
def shared_valid_dates(daily):
    return [d for d in STUDY_DATES if all(daily[s][d] is not None for s in daily)]


def count_hot_days(daily, dates, threshold_c):
    return {site: sum(1 for d in dates if daily[site][d] is not None and daily[site][d] >= threshold_c)
            for site in daily}
''',
    "fig2": '''
import matplotlib.dates as mdates

fig, ax = plt.subplots(figsize=(11, 4.5))
for d in sorted(set(STUDY_DATES) - set(shared)):
    x = mdates.date2num(d)  # date ± timedelta(hours=12) would round back to the same date
    ax.axvspan(x - 0.5, x + 0.5, color='0.88', linewidth=0)
for site in SITES:
    ax.plot(STUDY_DATES, [daily[site][d] for d in STUDY_DATES], marker='.', label=site)
ax.axhline(30, color='0.3', linestyle='--', linewidth=1, label='Hot day (30 °C)')
ax.set(title='Figure 2. Daily maximum temperature (shaded: not every site valid)',
       xlabel='Date', ylabel='Daily maximum (°C)', ylim=(19, 43))
ax.legend(ncol=4, loc='upper left')
fig.autofmt_xdate()
plt.show()
''',
    "fig3": '''
thresholds = (28, 30, 32)
fig, ax = plt.subplots(figsize=(7, 4))
width = 0.25
for i, site in enumerate(SITES):
    counts = [count_hot_days(daily, shared, t)[site] for t in thresholds]
    bars = ax.bar([x + (i - 1) * width for x in range(len(thresholds))], counts, width, label=site)
    ax.bar_label(bars)
ax.set_xticks(range(len(thresholds)), [f'≥ {t} °C' for t in thresholds])
ax.set(title=f'Figure 3. Hot days on the {len(shared)} shared valid dates', ylabel='Days')
ax.legend()
plt.show()
''',
    "heat": '''
KNOWN_HEAT_INDEX = [(90, 50, 95), (96, 65, 121), (86, 70, 95), (100, 40, 109)]


def heat_index_f(temp_f, rh_pct):
    """NWS heat index: Steadman's simple form, then the Rothfusz regression with adjustments."""
    t, rh = temp_f, rh_pct
    simple = 0.5 * (t + 61.0 + (t - 68.0) * 1.2 + rh * 0.094)
    if (simple + t) / 2 < 80:
        return simple
    hi = (-42.379 + 2.04901523 * t + 10.14333127 * rh - 0.22475541 * t * rh
          - 0.00683783 * t * t - 0.05481717 * rh * rh + 0.00122874 * t * t * rh
          + 0.00085282 * t * rh * rh - 0.00000199 * t * t * rh * rh)
    if rh < 13 and 80 <= t <= 112:
        hi -= (13 - rh) / 4 * math.sqrt((17 - abs(t - 95)) / 17)
    elif rh > 85 and 80 <= t <= 87:
        hi += (rh - 85) / 10 * (87 - t) / 5
    return hi
''',
    "sensitivity": '''
# An event runs from its first flagged hour up to (not including) the hour it drops back.
events = defaultdict(list)
for site, time, _ in flags:
    events[(site, time.date())].append(time)


def in_event(r):
    times = events.get((r['site'], r['time'].date()))
    return bool(times) and min(times) <= r['time'] < max(times)


for drop_event in (False, True):
    rows = [r for r in hourly if not (drop_event and in_event(r))]
    for min_hours in (12, 18, 20, 24):
        alt = daily_max_valid(rows, min_hours)
        alt_shared = shared_valid_dates(alt)
        for t in (28, 30, 32):
            counts = count_hot_days(alt, alt_shared, t)
            fewest = ', '.join(s for s in counts if counts[s] == min(counts.values()))
            print(f'drop event={drop_event!s:<5} MIN_HOURS={min_hours:<2} >= {t} °C '
                  f'({len(alt_shared)} dates): {counts} -> {fewest}')
''',
    "fig4": '''
fig, axes = plt.subplots(len(SITES), 1, figsize=(11, 7), sharex=True)
grid = {s: [[float('nan')] * len(STUDY_DATES) for _ in range(24)] for s in SITES}
index = {d: i for i, d in enumerate(STUDY_DATES)}
for r in hourly:
    grid[r['site']][r['time'].hour][index[r['time'].date()]] = r['temp_c']
for ax, site in zip(axes, SITES):
    image = ax.imshow(grid[site], aspect='auto', origin='lower', cmap='inferno', vmin=10, vmax=40)
    ax.set(title=site, ylabel='Hour')
fig.colorbar(image, ax=axes, label='Temperature (°C)')
axes[-1].set_xlabel('Day of study period (0 = 1 June)')
plt.show()
''',
}
