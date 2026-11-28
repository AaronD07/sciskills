import Practice.Defs

/-! Auxiliary definitions used by the closed-form lemmas. -/

namespace Practice

/-- Triangular numbers, via the closed form. -/
def triangular (n : Nat) : Nat := n * (n + 1) / 2

/-- `m` is a triangular number. -/
def IsTriangular (m : Nat) : Prop := ∃ n, triangular n = m

end Practice
