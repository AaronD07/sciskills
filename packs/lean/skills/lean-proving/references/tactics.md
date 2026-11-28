# Tactic and search guide

## Finding lemmas

| Tool | Use it for | Example |
| --- | --- | --- |
| `exact?` | A lemma that closes the goal as is | `example (a b : ℕ) (h : a ≤ b) : a < b + 1 := by exact?` |
| `apply?` | Lemmas whose conclusion matches the goal | suggests `apply Nat.lt_succ_of_le` |
| `rw?` | Rewrites that apply to the goal | lists candidate `rw [...]` steps |
| `simp?` | Which simp lemmas were used | prints `simp only [...]` to paste in |
| `#check @name` | A lemma's exact statement and arguments | `#check @mul_le_mul_left` |
| Loogle | Search by type pattern or constant names | `?a * ?b ≤ ?a * ?c`, `Real.sqrt, Real.log` |
| LeanSearch | Search in natural language | "square root is monotone" |

Mathlib names follow the statement: `mul_le_mul_left` proves something about
`mul`, `le` and `left`; hypotheses come after `_of_`: `lt_of_le_of_lt`.

## Which tactic for which goal

| Goal | Try |
| --- | --- |
| Linear arithmetic over ℕ or ℤ, including `-` and `/` by constants | `omega` |
| Linear inequalities over an ordered field | `linarith` |
| Nonlinear inequalities | `nlinarith [sq_nonneg (a - b), ...]` with hint terms |
| Ring identity | `ring`; with division, `field_simp` then `ring` |
| `0 < e` or `0 ≤ e` | `positivity` |
| Numerals: `2 ^ 10 = 1024`, `(3 : ℝ) / 4 < 1` | `norm_num` |
| Small decidable claim | `decide` |
| Monotonicity: `f a ≤ f b` from `a ≤ b` | `gcongr` |
| Casts between ℕ, ℤ, ℝ | `push_cast`, `norm_cast`, `exact_mod_cast` |
| Equality by extensionality | `ext`, `funext` |
| Case split | `rcases h with ⟨x, hx⟩ \| h`, `by_cases h : p`, `interval_cases n` |
| Induction | `induction n with \| zero => ... \| succ k ih => ...`; generalize first if the hypothesis is too weak |
| Logic and set-membership shuffling | `aesop`, `tauto`, `grind` |

## Habits that keep proofs stable

- Replace `simp` with the `simp only [...]` that `simp?` prints.
- Name hypotheses (`intro hx`, `obtain ⟨y, hy⟩ := h`) instead of relying on generated names.
- Keep a `have` for each mathematical step, with its statement written out.
- Prefer `exact` with a named lemma over a long automated search; it is faster and survives library changes.

## Tactics not to leave in a finished proof

`sorry`, `admit`, `native_decide`, and `decide` calls that need a raised
`maxRecDepth` to finish. The `lean-trust-audit` scan reports all of them.
