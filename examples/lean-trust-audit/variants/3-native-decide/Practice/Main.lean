import Practice.Defs

-- Not a wrong proof, but a wider trust base: `native_decide` asks the compiler,
-- not the kernel, to evaluate `sumTo 100`. The main theorems don't use it, so
-- a per-theorem check passes while a whole-project check does not.

theorem sumTo_100 : sumTo 100 = 5050 := by native_decide

theorem two_mul_sumTo (n : Nat) : 2 * sumTo n = n * (n + 1) := by
  induction n with
  | zero => rfl
  | succ k ih =>
    simp only [sumTo, Nat.mul_add, ih]
    simp only [Nat.add_mul, Nat.mul_one, Nat.one_mul]
    omega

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
