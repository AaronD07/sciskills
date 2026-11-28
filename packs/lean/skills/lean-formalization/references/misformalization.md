# Misformalization checklist

Each item is a way a Lean statement can type-check and still not mean the
mathematics intended. Check every statement against the whole list.

## Junk values

Lean makes partial functions total by returning a default value. Statements
that touch these points may be true, or false, for silly reasons.

| Expression | Lean's value | Watch for |
| --- | --- | --- |
| `a - b` on `ℕ` with `a < b` | `0` | `n - 1` at `n = 0`; use ℤ or add `1 ≤ n` |
| `a / b` on `ℕ` or `ℤ` | rounded down | `n / 2 * 2 = n` is false for odd `n` |
| `x / 0` in a field | `0` | identities like `x / x = 1` need `x ≠ 0` |
| `x⁻¹` at `0` | `0` | same |
| `Real.log x` for `x ≤ 0` | `Real.log |x|`, and `0` at `0` | add `0 < x` |
| `Real.sqrt x` for `x < 0` | `0` | add `0 ≤ x` |
| `Nat.factorial`, `choose` out of range | `0` or `1` by convention | check the edge |
| `⊤` in `ENNReal` or `EReal` | a real element | arithmetic with `⊤` follows its own rules |

## Ranges and indexing

- `Finset.range n` is `{0, ..., n-1}`; `Finset.Icc 1 n` is `{1, ..., n}`.
- Sums over an empty range are `0` and products are `1`; a statement can hold vacuously at `n = 0`.
- `Fin n` is empty when `n = 0`.
- List and array indices start at 0.

## Coercions

- `(n : ℝ)` versus `n` matters: `((a / b : ℕ) : ℝ)` divides in ℕ first, `(a : ℝ) / b` divides in ℝ. Use `push_cast` in a scratch proof to see where the casts sit.
- A numeral's type comes from context: `1 / 2` with no type ascription can be `ℕ`, where it is `0`. Mathlib's `RiemannHypothesis` writes `s.re = 1 / 2` with `s.re : ℝ`, so there it is one half.

## Quantifiers and binders

- `∀ ε > 0, ∃ δ > 0, ...` versus `∃ δ > 0, ∀ ε > 0, ...`: order changes the meaning.
- Explicit versus implicit arguments do not change truth, but they change how the theorem is used. Check `{x}` versus `(x)` against intended usage.
- With `autoImplicit` on, a misspelled name becomes a universally quantified variable. Turn it off.
- `variable` plus `include` adds hypotheses to every following theorem in the section. Read the section header, not only the theorem line.

## Vacuous and trivial statements

- Hypotheses that can never hold together make any conclusion provable. Prove `∃` examples that satisfy them.
- A statement that `simp` or `decide` closes immediately is usually not the statement meant.
- `True`, `x = x` and an implication from `False` are easy to produce by accident through shadowed definitions or wrong namespaces. Print the statement with `set_option pp.fullNames true` and `#check @thm`.

## Sets, types and structures

- `Set α` versus `Finset α` versus a `Type`: finiteness may be part of the type, not of a hypothesis.
- `Nonempty` and `Inhabited` assumptions hidden in instance arguments.
- Instance arguments such as `[NeZero N]` are hypotheses too; read them.
- Classical existence (`∃`) is not a construction; say so if the mathematician wanted an algorithm.

## Definitions written for the project

- Compare each to the textbook definition, condition by condition.
- Test it on two or three concrete examples where you know the answer.
- Prefer Mathlib's definition, even if a custom one would make the proof easier.
