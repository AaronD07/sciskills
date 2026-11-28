import Practice.Defs

/-! Basic facts about `sumTo`. -/

theorem sumTo_zero : sumTo 0 = 0 := rfl

theorem sumTo_succ (n : Nat) : sumTo (n + 1) = sumTo n + (n + 1) := rfl

theorem sumTo_one : sumTo 1 = 1 := rfl

theorem le_sumTo_succ (n : Nat) : n + 1 ≤ sumTo (n + 1) := by
  rw [sumTo_succ]; omega

theorem sumTo_le_succ (n : Nat) : sumTo n ≤ sumTo (n + 1) := by
  rw [sumTo_succ]; omega

theorem sumTo_mono {m n : Nat} (h : m ≤ n) : sumTo m ≤ sumTo n := by
  induction h with
  | refl => exact Nat.le_refl _
  | step _ ih => exact Nat.le_trans ih (sumTo_le_succ _)

theorem sumTo_pos {n : Nat} (h : 0 < n) : 0 < sumTo n := by
  cases n with
  | zero => contradiction
  | succ k => rw [sumTo_succ]; omega

theorem le_sumTo (n : Nat) : n ≤ sumTo n := by
  cases n with
  | zero => exact Nat.le_refl _
  | succ k => exact le_sumTo_succ k
