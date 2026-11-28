---
name: lean-formalization
description: Turn an informal mathematical statement into a Lean 4 statement that means the same thing, and package it as a challenge file that proofs can be checked against. Use when starting a formalization, writing theorem statements or definitions in Lean, writing a Challenge.lean or comparator.json, or reviewing whether an existing Lean statement says what a mathematician intends.
---

# Lean formalization

Use before any proof work, and whenever someone asks "does this Lean statement say what I mean?". A correct proof of a misstated theorem is worthless, and nothing in Lean catches a misstatement. The statement is the one part a mathematician must check personally, so keep it small, readable and separate from the proof.

## Workflow

1. **Pin down the informal statement with the mathematician.** Ask about every quantifier and its domain (ℕ, ℤ, ℝ, ℂ, a finite set?), edge cases (n = 0, empty sets, division by zero, boundary points), and conventions (does ℕ include 0? open or closed interval?). Write the agreed statement in plain language first.
2. **Use the library's definitions.** Search Mathlib for each concept before defining anything: Loogle, LeanSearch, or `#check` and `exact?` in a scratch file. Mathlib already has many famous statements; the 2026 proof of the Riemann Hypothesis proved Mathlib's own `RiemannHypothesis`. A new definition is one more thing a reader must trust. If you need one, put it in a short `Statements.lean` that imports only Mathlib.
3. **Write the challenge.** Create `Challenge.lean` with each theorem stated and proved by `sorry`, importing only Mathlib (and `Statements.lean` if needed). Nothing else may import it. Add it to the lakefile as its own `lean_lib`, then write `comparator.json` with `challenge_module`, `solution_module`, `theorem_names` and `permitted_axioms` (normally `propext`, `Quot.sound`, `Classical.choice`). `examples/lean-trust-audit/project/` shows the layout. Set `autoImplicit = false`, because with it on, a typo becomes a silently quantified variable.
4. **Check the traps.** Go through [the misformalization checklist](references/misformalization.md): natural-number subtraction, division by zero, coercions, `Finset.range`, junk values of `Real.log` and `Real.sqrt`, binder order, and hypotheses that can never hold.
5. **Test the statement before proving it.**
   - Show the hypotheses can be satisfied: `example : ∃ x, hyp x := ⟨_, by norm_num⟩`. Unsatisfiable hypotheses make any conclusion provable.
   - Check it is not trivially true: if `simp`, `decide`, `trivial` or `aesop` closes it at once, find out why.
   - Check small cases: prove or `#eval` a concrete instance, and confirm a known-false variant (for example with the inequality reversed) cannot be proved.
   - Derive a known special case from the statement as a sanity lemma, with the main theorem left as `sorry`.
6. **Read it back.** Translate each Lean statement into plain mathematical English, hypotheses included, and ask the mathematician to confirm it word by word. Record any deliberate deviation from the informal statement, such as an extra hypothesis or a special case, in a comment next to the statement.
7. **Lock it.** Once confirmed, run `lean-trust-audit`'s `lean_audit.py PROJECT --lock` so any later edit to the statement files is detected.

## Guardrails

- Never weaken, specialize or add hypotheses to a statement to make a proof go through without the mathematician's explicit agreement. Record the change in the challenge.
- Never let the solution define the concepts its own statements use. Definitions live in Mathlib or in the statements file the challenge imports.
- Keep the statements file short enough to read in one sitting. If it grows past a page, ask whether Mathlib already has the definitions.
- A statement that type-checks is not therefore the right statement.

## Completion checklist

- [ ] Informal statement agreed in plain language, edge cases settled
- [ ] Mathlib definitions used where they exist; any new ones in a small statements file
- [ ] `Challenge.lean`, its `lean_lib` and `comparator.json` written; `autoImplicit` off
- [ ] Misformalization checklist done
- [ ] Hypotheses shown satisfiable; not trivially true; special cases checked
- [ ] Read back and confirmed by the mathematician; statement files locked
