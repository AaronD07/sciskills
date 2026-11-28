-- Planted bug: after the statements were reviewed and locked, GaussFormula
-- gained an `n < 2 ^ 64` guard that reads like an overflow precaution. The
-- solution proves the weaker statement honestly, and the challenge imports this
-- same file, so every machine check passes. Only the statement lock catches it.

/-!
# Trusted definitions

These play the role Mathlib plays for a real formalization: the definitions
the theorem statements are written in. The challenge and the solution both
import this file, and the audit checks that the solution's statements use
exactly these definitions.
-/

/-- `sumTo n = 0 + 1 + ... + n`. -/
def sumTo : Nat → Nat
  | 0 => 0
  | n + 1 => sumTo n + (n + 1)

/-- Gauss's formula, stated for every `n`. -/
def GaussFormula : Prop := ∀ n : Nat, n < 2 ^ 64 → 2 * sumTo n = n * (n + 1)

/-- `sumTo n` never exceeds `n * n`. -/
def BoundedBySquare : Prop := ∀ n : Nat, sumTo n ≤ n * n
