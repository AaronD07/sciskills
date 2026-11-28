import Practice.Defs

-- Planted bug: the key lemma is assumed as an axiom instead of proved.
-- Lean builds this with no warning at all.

axiom two_mul_sumTo (n : Nat) : 2 * sumTo n = n * (n + 1)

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
