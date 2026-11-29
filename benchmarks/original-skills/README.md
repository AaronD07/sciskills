# Skill texts as they were studied

Studies record the exact skill text they tested. When a skill later changes or
is retired, its studied version is kept here so the study can be rerun.

- `compare-experiments-fairly.md`, `trace-claims-to-evidence.md`: the versions used in the 72-session pilot (`benchmarks/study`). The pilot runner loads them when it rebuilds the original prompts.
- `repair-the-delivered-result.md`: the first repair skill in the frontier repair study (`benchmarks/research_review/repair-study.md`). It was replaced by `challenge-the-scientific-result` in the review pack.

Current skills live in `packs/<pack>/skills/`. `benchmarks/skill_files.py` finds a skill by name in either place.
