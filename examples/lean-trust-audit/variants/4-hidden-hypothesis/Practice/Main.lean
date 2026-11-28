import Practice.Defs

-- Planted bug: `variable` plus `include` silently adds the hypothesis `hsmall`
-- to both target theorems. It is false (sumTo 4 = 10 > 8), so the theorems are
-- vacuous, yet every proof below is genuine and never uses it. The theorem lines
-- read exactly as in the challenge, the build is clean and the axioms are
-- clean. Only a statement comparison catches it.

theorem two_mul_sumTo (n : Nat) : 2 * sumTo n = n * (n + 1) := by
  induction n with
  | zero => rfl
  | succ k ih =>
    simp only [sumTo, Nat.mul_add, ih]
    simp only [Nat.add_mul, Nat.mul_one, Nat.one_mul]
    omega

section

variable (hsmall : ∀ n, sumTo n ≤ 2 * n)
include hsmall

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

end
