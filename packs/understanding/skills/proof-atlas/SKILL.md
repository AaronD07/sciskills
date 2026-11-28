---
name: proof-atlas
description: Make a large formal proof understandable to people by mapping its structure from the Lean source, including the spine of results every route to the main theorem passes through, load-bearing lemmas, regions of mathematics, background versus new results, and a reading order. Use when someone needs to understand, review, referee, present or teach a Lean formalization they did not write, when a proof is too large to read linearly, or when asked "what does this proof actually rest on?".
---

# Proof atlas

Use when a formal proof is correct, or claimed to be, but nobody understands it. A machine-checked proof that no person can follow teaches nothing and cannot be built on. The 2026 Riemann Hypothesis formalization is 113,650 lines in its compact edition, and its value to mathematics depends on people being able to read it.

## Workflow

1. **Map it.** Run `python3 scripts/lean_map.py PROJECT --markdown guide.md --json atlas.json` from this skill's folder. It reads the source only, so it needs no build, and it finishes in seconds even for very large proofs. It uses the target theorems in `comparator.json`, or the theorem passed with `--main`. It reports:
   - **the spine:** the dominators of the main theorem, meaning results every chain of reasoning to it passes through, with the authors' docstrings
   - **load-bearing lemmas:** results used most widely across the proof
   - **regions:** folder-level areas, with counts of what the main theorem uses and how many results are marked as known
   - **a reading order** from foundations to the main theorem
2. **Check the map against the authors' own outline.** Large formalizations usually have a guide, a blueprint or module docstrings. The RH proof's `Main.lean` describes "the spine of the proof" in prose, and the computed spine should agree with it. Where they disagree, find out why before presenting either.
3. **Separate the new from the known.** Distinguish results the authors label as known or background (`Known result`, `src/Lib`, Mathlib) from the new argument. A reader's attention belongs on the new parts. Background results need a citation, not a re-derivation.
4. **Open up individual steps.** For any spine step, run `python3 scripts/lean_map.py PROJECT --explain NAME`. It prints the statement, then a proof outline that interleaves the intermediate claims (`have`, `obtain`, `calc`, `set`, case splits) with the authors' own inline comments, followed by the results the proof uses and the declarations that use it. For `star_inequality` in the RH proof, the outline shows a crude bound, then a two-sided estimate built from `integral_forms_long`, then "divide by `d`; `h_main` cancels".
5. **Write the human outline.** For each spine step, write one or two sentences in ordinary mathematical language: what it says, why it is needed, and what it hands to the next step. Quote the authors' docstrings, and mark your paraphrases as yours.
6. **Publish an explorable atlas if useful.** `site/proof-atlas/index.html` in this repository is a template: copy it and point it at the new `atlas.json`. It shows the spine on the critical line, the regions, a searchable index of every declaration, and the trust status.
7. **Pair it with the trust audit.** Understanding is not verification. Report the `lean-trust-audit` verdict alongside the map, and the statement lines a person must read.

## Guardrails

- The dependency graph is approximate. Names are resolved textually against each file's imports, so instances, notation and lemmas found by tactics are missed. Never present it as a certificate or as a complete dependency list.
- Do not invent the meaning of a lemma. If a declaration has no docstring, say so, or read its statement and paraphrase it carefully, marked as a paraphrase.
- Credit the authors. Docstrings and structure are theirs; follow the project's licence when republishing extracts.

## Completion checklist

- [ ] `lean_map.py` run; spine, load-bearing lemmas, regions and reading order produced
- [ ] Spine compared with the authors' own outline; disagreements explained
- [ ] New results separated from known background
- [ ] Human outline written, with paraphrases marked
- [ ] Trust audit verdict and the statement lines reported alongside
