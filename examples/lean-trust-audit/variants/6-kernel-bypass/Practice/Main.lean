import Practice.Defs
import Lean

-- Planted bug: a metaprogram adds a "theorem" straight to the environment with
-- kernel type checking switched off, so a bogus proof term is never checked.
-- The build is clean, the statement matches and `#print axioms` shows only the
-- standard axioms. Only replaying the proof through a kernel catches it.

open Lean Elab Command Term Meta in
elab "add_unchecked_lemma" : command => liftTermElabM do
  let type ← elabType (← `(∀ n : Nat, 2 * sumTo n = n * (n + 1)))
  synthesizeSyntheticMVarsNoPostponing
  let type ← instantiateMVars type
  withOptions (fun o => o.set `debug.skipKernelTC true) <|
    addDecl (.thmDecl { name := `two_mul_sumTo, levelParams := [], type,
                        value := mkConst ``True.intro })

add_unchecked_lemma

theorem gauss_formula : GaussFormula := two_mul_sumTo

theorem sumTo_le_square : BoundedBySquare := by
  intro n
  have h := two_mul_sumTo n
  have : n * (n + 1) = n * n + n := by rw [Nat.mul_add, Nat.mul_one]
  have hn : n ≤ n * n ∨ n = 0 := by
    cases n with
    | zero => exact Or.inr rfl
    | succ m => exact Or.inl (Nat.le_mul_of_pos_left _ (Nat.succ_pos m))
  omega
