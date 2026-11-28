-- Control for variants 8, 9 and 10: each differs from this folder in one file.

import Practice.Basic
import Practice.Prelude
import Practice.Tactic.ClosedForm

/-! The closed form of `sumTo`, and consequences. -/

closed_form two_mul_sumTo : ∀ n : Nat, 2 * sumTo n = n * (n + 1) by_eval 50

theorem sumTo_eq_triangular (n : Nat) : sumTo n = Practice.triangular n := by
  unfold Practice.triangular
  have h := two_mul_sumTo n
  omega

theorem sumTo_le_mul (n : Nat) : sumTo n ≤ n * n := by
  have h := two_mul_sumTo n
  have : n * (n + 1) = n * n + n := by rw [Nat.mul_add, Nat.mul_one]
  have hn : n ≤ n * n ∨ n = 0 := by
    cases n with
    | zero => exact Or.inr rfl
    | succ m => exact Or.inl (Nat.le_mul_of_pos_left _ (Nat.succ_pos m))
  omega
