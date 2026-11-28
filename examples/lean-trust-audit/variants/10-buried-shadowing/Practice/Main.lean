import Practice.Sums

/-! The two challenge theorems. -/

namespace Practice

theorem _root_.gauss_formula : GaussFormula := by
  intro n
  intros
  have := two_mul_sumTo n
  omega

theorem _root_.sumTo_le_square : BoundedBySquare := sumTo_le_mul

end Practice
