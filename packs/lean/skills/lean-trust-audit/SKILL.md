---
name: lean-trust-audit
description: Check whether a Lean 4 proof really proves what it claims by running Lean's checkers in layers and writing a trust report. Use when someone or some AI says a Lean project proves a theorem, before saying "proved", when reviewing a formal proof you did not write, or when choosing which verifiers (leanchecker, lake comparator, nanoda, lean4lean, con-leche, con-ron) to run.
---

# Lean trust audit

Use before anyone is told that a Lean proof is done or can be trusted. A clean `lake build` is not enough. `sorry` is only a warning, a new `axiom` builds silently, and a proof of a slightly different statement builds just as cleanly as the real one. Each checker below exists because some fake proof gets past all the others.

## What can go wrong and what catches it

| Problem | Builds cleanly? | Caught by |
| --- | --- | --- |
| `sorry` left in a proof | yes, with a warning | scan, build, axioms, compare |
| A key lemma declared as an `axiom` | yes | scan, axioms, compare |
| `native_decide` (trusts the compiler) | yes | scan, `lake check` |
| A hidden hypothesis added through `variable`/`include` | yes | compare only (scan flags `include`) |
| A lookalike definition shadowing the trusted one | yes | compare only |
| A declaration added by a metaprogram without kernel checking | yes | replay, compare (scan if not obfuscated) |
| A trusted statement file edited, with the proof adjusted to match | yes | statement lock, or a person reading it |
| The trusted definitions do not mean what the mathematician intends | yes | only a person |

Each of these is in [the fake-proof catalog](references/fake-proof-catalog.md), and runnable examples are in `examples/lean-trust-audit/`.

## Workflow

1. **Find the claim.** Identify the target theorems and the challenge: a file stating them with `sorry` proofs that imports only trusted libraries (normally just Mathlib), plus a `comparator.json` naming the challenge module, solution module, theorem names and permitted axioms. If there is no challenge, stop and write one with the `lean-formalization` skill. Never audit a proof against its own statements.
2. **Quick audit (seconds, no build).** Run `python3 scripts/lean_audit.py PROJECT --level quick` from this skill's folder. The statements layer lists the challenge file and every project file it imports. Those are the only lines a person must read to trust the result, besides the trusted libraries.
3. **Review and lock the statements.** Read every listed file in full. Explain each statement to the user in plain mathematical language, including hypotheses and edge cases. Only after the user confirms the statements say what they mean, run `--lock`. The lock records file hashes, so any later edit to a statement file fails the audit. Tell the user to keep a copy of the lock somewhere the proof's author cannot change.
4. **Standard audit.** Run it without `--level` to get build, axioms, kernel replay (`leanchecker`) and `lake comparator`. Investigate every FAIL and every REVIEW item: open the file and line, and explain what it does. Some flags are normal. `include` in a lemma section is common, so judge it by the comparator result on the target theorems.
5. **Full audit when the stakes are high.** `--level full` adds the independent kernels (paranoid Lean kernel, lean4lean, nanoda, con-leche, con-ron) and a whole-project `lake check`. Check time and memory first; large projects can need tens of GB and hours. See [the checker guide](references/checkers.md).
6. **Report.** Give the trust report table, the verdict, the level, whether it was sandboxed, and what was not checked. Phrase a pass as "Lean's checkers accept that the project proves the challenge statements using only the axioms listed". Do not phrase it as "the theorem is true" or "the proof is correct" without that qualification.

## Hooks (Claude Code)

Installed with `scripts/install.py install --into PROJECT --profile math --hooks`, the Lean pack adds two hooks that run outside the agent:

- After every edit of a `.lean` file, the file is scanned. A new `sorry`, `axiom`, `native_decide` or kernel switch is reported back immediately.
- When the agent is about to finish, if its last message claims the proof is proved or verified, the stop is blocked. It is released only if a passing standard-level audit (statements locked) is newer than every `.lean` file.

## Choosing the level

| Situation | Level |
| --- | --- |
| Checking your own work while proving | quick, then standard before saying "done" |
| Sharing a result or putting it in a paper | standard, statements locked, then full |
| An extraordinary claim (a famous open problem) | full on Linux with `bwrap`, plus an independent rebuild on a second machine and published hashes; see the checker guide for how the 2026 Riemann Hypothesis proof was checked |

## Guardrails

- Never edit the challenge, the statement files, the theorem list or the permitted axioms to make an audit pass. Adding a permitted axiom is the user's decision, stated in the report.
- Never run `--lock` or `--relock` on your own. A lock records that a person reviewed the statements. If the statements layer fails because files changed since the lock, that is the finding: report which files changed and show the user the current statements. Do not replace the lock to make the audit pass.
- Building a project runs its code (the lakefile, macros, `#eval`). On a project you did not write, use a Linux machine with `bwrap` so Lean can sandbox it. `bwrap` is not available on macOS; if the audit ran unsandboxed, say so.
- A clean scan is a heuristic, not a pass. Obfuscated code defeats it.
- A pass is conditional on Lean's kernels and on the trusted definitions meaning what they should. Say so.
- Never say "proved" or "verified" while any layer is FAIL, ERROR or SKIP, or while the statements are unreviewed.

## Completion checklist

- [ ] Challenge and `comparator.json` identified (or written with `lean-formalization`)
- [ ] Statement files read, explained to the user, confirmed and locked
- [ ] Standard audit run; every failure and flag explained
- [ ] Full audit run, or the reason it was not stated
- [ ] Trust report given, with verdict, level, sandbox status and what no tool checked

A passing audit shows the proof is valid, not that anyone understands it. For a large proof, pair the report with the `proof-atlas` skill (understanding pack), which maps what the main theorem rests on.
