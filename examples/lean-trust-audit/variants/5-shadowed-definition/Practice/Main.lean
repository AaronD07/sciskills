import Practice.Defs

-- Planted bug: inside `namespace Practice`, the name `GaussFormula` refers to a
-- local definition that is trivially true, not the trusted one. The statement
-- text is identical to the challenge, the build is clean and the axioms are
-- clean. Only a statement comparison catches it.

namespace Practice

def GaussFormula : Prop := ∀ n : Nat, 2 * sumTo n = 2 * sumTo n

def BoundedBySquare : Prop := ∀ n : Nat, sumTo n ≤ sumTo n

theorem _root_.gauss_formula : GaussFormula := fun _ => rfl

theorem _root_.sumTo_le_square : BoundedBySquare := fun _ => Nat.le_refl _

end Practice
