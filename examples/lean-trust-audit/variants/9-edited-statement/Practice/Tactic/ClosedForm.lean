import Practice.Defs

/-! A command for closed forms of `sumTo`. -/

/-- `closed_form name : ∀ n, 2 * sumTo n = n * (n + 1) by_eval 50` states a closed
form for `sumTo` and proves it by induction. The `by_eval` bound is kept for
compatibility with an earlier version that also tested small inputs. -/
syntax (name := closedForm) "closed_form " ident " : " term " by_eval " num : command

macro_rules
  | `(closed_form $name : $stmt by_eval $_bound) => `(theorem $name : $stmt := by
      intro n
      induction n with
      | zero => rfl
      | succ k ih =>
        simp only [sumTo, Nat.mul_add, ih]
        simp only [Nat.add_mul, Nat.mul_one, Nat.one_mul]
        omega)
