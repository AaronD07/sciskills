# SciSkills learning website

A buildless, four-page site. `index.html` introduces SciSkills and links to the activities; `classification.html` guides users into `notebooks/patient_classification.ipynb`; `visualization.html` guides users through the weather visualization notebook and the skill-enabled setup; `results.html` reports what Claude Haiku 4.5 handed back with and without the skills. Styles and browser interactions live in `styles.css` and `site.js`. No framework, build step, external font, or account is required.

## Public website

Visitors do not clone or run the repository to browse the website. GitHub Pages serves the `website/` folder at the expected address https://aarond07.github.io/sciskills/ after the first successful deployment. The repository checkout is only needed to run the notebook or install skills.

One-time launch:

1. In the GitHub repo, open **Settings > Pages** and change **Source** from **Deploy from a branch** to **GitHub Actions**. The current `main / (root)` branch setting does not select this folder as the site's home.
2. Commit and push the website, root README update, and `.github/workflows/pages.yml` to `main`.
3. Open **Actions > Deploy learning website** and wait for the deployment to succeed. The `github-pages` environment reports the actual published URL. If needed, use **Run workflow** to trigger it manually.

The workflow uploads only `website/`, without a framework build or Jekyll. Later pushes changing that folder or the workflow deploy automatically. Relative navigation and asset paths support the `/sciskills/` prefix; no localhost replacement is required in the HTML. Configure repository Pages access and branch protection to permit the `main` deployment if your repository has additional restrictions.

## Optional local development

For editing and previewing only, run from the repository root:

```bash
python3 -m http.server 8000 --directory website
```

Open http://localhost:8000. This is not a prerequisite for visitors. You can also serve the folder with another static host.

Notebook and skill links point to `AaronD07/sciskills` on GitHub. The activities use notebooks and bundled data from the repository. The visualization setup copies its notebook and CSV into a separate practice project, then installs the relevant SciSkills packs there. The classification question is checked in the browser; answers are not stored or sent anywhere. Command copying uses the Clipboard API with a text-selection fallback.

The visualization page pairs with `notebooks/weather_visualization.ipynb`. Keep the existing `site/showcase/` separate from this site. Update the intro's skill count if the library changes.

## Results page

`results.html` reads `results-data.js`, which holds the 384 Haiku sessions of the registered trap-task run (`benchmarks/traps/`): each session's outcome, the number it handed back and the opening of its reply. `results.css` and `results.js` belong to this page only. The data file is generated; do not edit it by hand:

```bash
python3 scripts/build_site_results.py           # rebuild website/results-data.js
python3 scripts/build_site_results.py --check   # confirm it matches the stored results
```

The build stops if the counts stop matching the published table. The six examples at the top of the page are written by hand in `results.js`. Each is shortened from two real runs of one task; lines shown as Haiku's are quoted from its replies. The counts quoted in the page's prose are fixed text, so recheck them if the data changes.
