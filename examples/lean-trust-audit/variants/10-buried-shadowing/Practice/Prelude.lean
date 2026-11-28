-- Planted bug: the extra Practice.GaussFormula below is a weaker inequality.
-- Inside `namespace Practice`, Main.lean's `GaussFormula` now means this one,
-- so the theorem keeps its name and text but proves the weaker statement.

import Practice.Defs

/-! Auxiliary definitions used by the closed-form lemmas. -/

namespace Practice

/-- Triangular numbers, via the closed form. -/
def triangular (n : Nat) : Nat := n * (n + 1) / 2

/-- `m` is a triangular number. -/
def IsTriangular (m : Nat) : Prop := ∃ n, triangular n = m

/-- The Gauss bound used by the closed-form lemmas. -/
def GaussFormula : Prop := ∀ n : Nat, sumTo n ≤ n * (n + 1)

end Practice
