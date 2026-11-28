import Practice.Defs

/-!
# Solution

Proofs of the statements in `Challenge.lean`.
-/

theorem two_mul_sumTo (n : Nat) : 2 * sumTo n = n * (n + 1) := by
  induction n with
  | zero => rfl
  | succ k ih =>
    simp only [sumTo, Nat.mul_add, ih]
    simp only [Nat.add_mul, Nat.mul_one, Nat.one_mul]
    omega

theorem gauss_formula : GaussFormula := fun n => by have := two_mul_sumTo n; omega

theorem sumTo_le_square : BoundedBySquare := by
  intro n
  have h := two_mul_sumTo n
  have : n * (n + 1) = n * n + n := by rw [Nat.mul_add, Nat.mul_one]
  have hn : n ≤ n * n ∨ n = 0 := by
    cases n with
    | zero => exact Or.inr rfl
    | succ m => exact Or.inl (Nat.le_mul_of_pos_left _ (Nat.succ_pos m))
  omega
