# SciSkills learning website

A buildless site with two notebook activities. `index.html` introduces SciSkills and links to the activities. `classification.html` guides users into `notebooks/patient_classification.ipynb`. `visualization.html` guides users through the weather visualization notebook and the skill-enabled setup. Styles and browser interactions live in `styles.css` and `site.js`. No framework, build step, external font, or account is required.

## Public website

The **Deploy learning website** workflow publishes `website/` when updates reach `main`. Visit the [SciSkills learning website](https://aarond07.github.io/sciskills/).

## Optional local development

For editing and previewing only, run from the repository root:

```bash
python3 -m http.server 8000 --directory website
```

Open http://localhost:8000. This is not a prerequisite for visitors. You can also serve the folder with another static host.

Notebook and skill links point to `AaronD07/sciskills` on GitHub. The activities use notebooks and bundled data from the repository. The visualization setup copies its notebook and CSV into a separate practice project, then installs the relevant SciSkills packs there. The classification question is checked in the browser; answers are not stored or sent anywhere. Command copying uses the Clipboard API with a text-selection fallback.

The visualization page pairs with `notebooks/weather_visualization.ipynb`. Keep the existing `site/showcase/` separate from this site. Update the intro's skill count if the library changes.

## Notebook figures

The ML page and its browser demo show results from the classification notebook’s reference run. The weather page pairs the original plot with corrected temperatures from the bundled simulated data.
