/-!
# Trusted definitions

These play the role Mathlib plays for a real formalization: the definitions
the theorem statements are written in. The challenge and the solution both
import this file, and the audit checks that the solution's statements use
exactly these definitions.
-/

-- Planted bug: this trusted file was edited so that `GaussFormula` only claims
-- an inequality. The challenge imports this same file, so the challenge and the
-- solution still agree: every machine check, Comparator included, passes.
-- Only a person reading the statement files, or the lock made when they did,
-- catches it.

/-- `sumTo n = 0 + 1 + ... + n`. -/
def sumTo : Nat → Nat
  | 0 => 0
  | n + 1 => sumTo n + (n + 1)

/-- Gauss's formula, stated for every `n`. -/
def GaussFormula : Prop := ∀ n : Nat, sumTo n ≤ n * (n + 1)

/-- `sumTo n` never exceeds `n * n`. -/
def BoundedBySquare : Prop := ∀ n : Nat, sumTo n ≤ n * n
