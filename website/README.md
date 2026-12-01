# SciSkills learning website

A buildless site with two notebook activities and a results page. `index.html` introduces SciSkills and links to the activities. `classification.html` guides users into `notebooks/patient_classification.ipynb`. `visualization.html` guides users through the weather visualization notebook and the skill-enabled setup. Styles and browser interactions live in `styles.css` and `site.js`. No framework, build step, external font, or account is required. `results.html` reports what Claude Haiku 4.5 handed back with and without the skills.

## Public website

The **Deploy learning website** workflow publishes `website/` when updates reach `main`. Visit the [SciSkills learning website](https://aarond07.github.io/sciskills/).

## Optional local development

For editing and previewing only, run from the repository root:

```bash
python3 -m http.server 8000 --directory website
```

Open http://localhost:8000. This is not a prerequisite for visitors. You can also serve the folder with another static host.

Notebook and skill links point to `AaronD07/sciskills` on GitHub. The activities use notebooks and bundled data from the repository. The visualization setup copies the notebook, the analyst's script (`weather_prep.py`) and `data/` into a separate practice project, then installs the `core`, `numerics`, `data-stats`, `review` and `understanding` packs there. It never copies `notebooks/instructor/`, which holds the answer key. The classification question is checked in the browser; answers are not stored or sent anywhere. Command copying uses the Clipboard API with a text-selection fallback.

The visualization page pairs with `notebooks/weather_visualization.ipynb`. When the activity changes, keep the page's setup commands, pack list and starter prompt in step with the notebook. `tests/test_weather_activity.py` checks the notebook and data, not the page. The "Show answer" text quotes figures from the data (elevations, the 12 °C gap), so recheck them if the data is regenerated. Update the intro's skill count if the library changes.

## Notebook figures

The ML page and its browser demo show results from the classification notebook’s reference run. The weather page pairs the analyst’s plot with the checked one. `python3 notebooks/instructor/make_site_figures.py` regenerates both in the site palette (needs matplotlib).

## Results page

`results.html` reads `results-data.js`, which holds the 384 Haiku sessions of the registered trap-task run (`benchmarks/traps/`): each session's outcome, the number it handed back and the opening of its reply. `results.css` and `results.js` belong to this page only. The data file is generated; do not edit it by hand. The build script and the stored runs it reads are on the `v2` branch:

```bash
python3 scripts/build_site_results.py           # rebuild website/results-data.js
python3 scripts/build_site_results.py --check   # confirm it matches the stored results
```

The build stops if the counts stop matching the published table. The six examples at the top of the page are written by hand in `results.js`. Each is shortened from two real runs of one task; lines shown as Haiku's are quoted from its replies. The counts quoted in the page's prose are fixed text, so recheck them if the data changes.
