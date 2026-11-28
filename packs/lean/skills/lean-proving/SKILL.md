---
name: lean-proving
description: Set up a Lean 4 and Mathlib project and write proofs with a step-by-step sorry-skeleton loop, using Lean's error messages, tactics and Mathlib search. Use when writing, repairing or finishing Lean proofs, when a Lean or Mathlib build or install is failing or slow, or when a proof attempt is stuck.
---

# Lean proving

Use while working on Lean proofs, after the statement has been settled with `lean-formalization`. The goal is a finished proof that the `lean-trust-audit` skill accepts, not one that merely builds.

## Workflow

1. **Check the setup** ([setup guide](references/setup.md)). The project needs a `lean-toolchain` file and a `lake-manifest.json` with a pinned Mathlib commit, and the two must match. Run `lake exe cache get` before the first build, so Mathlib is downloaded rather than compiled; compiling Mathlib from source takes hours. Check memory and disk before building a large project.
2. **Never touch the statement.** Prove the theorem exactly as written in the challenge. If it looks false or needs another hypothesis, stop and take that to the mathematician (see `lean-formalization`).
3. **Write a skeleton.** Break the proof into named steps (`have h1 : ... := by sorry`) that follow the mathematical argument. Build it. Every remaining `sorry` is a visible to-do, and Lean confirms the steps fit together before any of them is proved.
4. **Fill one `sorry` at a time.** After each change, build (`lake build`, or `lake env lean File.lean` for one file). Read the first error and the goal it shows; later errors are often consequences of the first. If the `lean-lsp-mcp` server is available, use it to read goal states at any position.
5. **Search before proving.** Most lemmas already exist. Use `exact?`, `apply?` and `rw?` in place, Loogle for type patterns (for example `?a * ?b ≤ ?a * ?c`), and LeanSearch for natural-language queries. Mathlib's naming convention lets you guess names: `mul_le_mul_left`, `Nat.succ_le_iff`. See [the tactic guide](references/tactics.md).
6. **Use automation deliberately.** Try the tactic made for the goal shape: `omega` for linear arithmetic on ℕ and ℤ, `linarith`/`nlinarith` for ordered fields, `ring` for commutative-ring identities, `positivity` for `0 < e`, `norm_num` for numerals, `simp` with specific lemmas, `gcongr` for monotonicity, `decide` for small finite checks, and `aesop` or `grind` as a general search. Replace `simp?`'s suggestion with the `simp only [...]` it prints, so the proof does not break when Mathlib changes.
7. **When stuck, change approach.** After three failed attempts at the same step, stop repeating it. Test the claim on small cases (`#eval`, `decide`), since it may be false as stated. Then split the step into smaller lemmas, generalize it (induction often needs a stronger statement), or ask the mathematician for the informal argument for this step.
8. **Finish properly.** Remove every `sorry`. Do not add `axiom`s, `native_decide`, `set_option debug.*` or `unsafe` code. Raise `maxHeartbeats` only for a named declaration, with a comment. Then run the `lean-trust-audit` skill at the standard level before saying the proof is done.

## Large projects

- Keep files to a few hundred lines and make the import graph shallow, so a change rebuilds little. Build one module with `lake build Module.Name`.
- Put general lemmas, the kind Mathlib could have, in a library folder that never imports the main argument. The compact 2026 Riemann Hypothesis proof does this (`src/Lib` never imports `src/New`).
- Budget build time. That proof's compact edition (about 76,000 lines) takes one to two hours on 12 cores with 24 GB of memory.

## Guardrails

- Never weaken, specialize or restate the theorem being proved.
- Never claim progress by counting lines or lemmas. The only progress measure is `sorry` count and a passing audit.
- Do not upgrade Lean or Mathlib in the middle of a proof without asking. Version bumps break proofs and invalidate caches.
- Do not leave `simp?`, `exact?` or `decide` searches that time out in the final proof.

## Completion checklist

- [ ] Toolchain and Mathlib versions pinned and matching; cache used
- [ ] Statement unchanged from the challenge
- [ ] No `sorry`, `axiom`, `native_decide`, `debug` options or unsafe code
- [ ] Every raised limit commented
- [ ] `lean-trust-audit` standard level passed; report shared
