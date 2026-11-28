# Proof Atlas

An explorable map of the compact Lean proof of the Riemann Hypothesis
(github.com/lsernau/grh-lean, `grh-compact/`, commit 72fead1), built by the
`proof-atlas` skill's `lean_map.py` from the source alone.

- `index.html`: the page (open it through a local web server, for example
  `python3 -m http.server` in this folder, because it fetches the data file).
- `atlas-data.json`: generated data. Declaration names, locations and docstrings
  come from the grh-lean repository (Copyright 2026 Anthropic, PBC, Apache License
  2.0); the graph, spine and rankings are computed by `lean_map.py`.

Regenerate:

```bash
git clone --depth 1 https://github.com/lsernau/grh-lean.git
python3 packs/understanding/skills/proof-atlas/scripts/lean_map.py grh-lean/grh-compact --json site/proof-atlas/atlas-data.json
```

The dependency graph is approximate (names are resolved textually against each
file's imports). It is a reading guide, not a certificate.
