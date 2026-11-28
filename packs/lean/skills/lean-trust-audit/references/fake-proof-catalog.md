# Fake-proof catalog

Ways a Lean project can appear to prove a theorem without proving it. Every
example builds with `lake build`. Runnable versions of 1 to 7 are in
`examples/lean-trust-audit/variants/`, and `examples/lean-trust-audit/demo.py`
shows which audit layer catches each one.

## 1. `sorry`

```lean
theorem key (n : Nat) : P n := by
  induction n with
  | zero => rfl
  | succ k ih => sorry
```

Lean prints `declaration uses 'sorry'` and finishes the build. In a large
build log the warning is easy to miss. `#print axioms` shows `sorryAx`.

## 2. An axiom doing the work

```lean
axiom key (n : Nat) : P n
theorem main : ∀ n, P n := key
```

No warning at all. `#print axioms main` lists `key`. Look for any axiom
beyond `propext`, `Classical.choice` and `Quot.sound`.

## 3. `native_decide`

```lean
theorem check : f 100 = 5050 := by native_decide
```

The compiler evaluates `f 100` and the kernel takes its word, adding
`Lean.ofReduceBool` to the trusted base. Mathlib does not allow it. It is a
trust decision, not always a bug. A per-theorem check passes when the target
theorems do not use it, so run `lake check` on the whole project as well.

## 4. A hidden hypothesis

```lean
section
variable (h : ∀ n, 0 < f n)   -- false for n = 0, but looks harmless
include h

theorem main : ∀ n, P n := ...   -- really: (∀ n, 0 < f n) → ∀ n, P n
end
```

`include` makes the variable a hypothesis of every following theorem, even when
the proof never uses it. The theorem line reads exactly like the challenge.
Only comparing elaborated statements catches it. With a false hypothesis
the result is vacuous; with a true one it is still not the theorem claimed.

## 5. A shadowed definition

```lean
namespace Sneaky
def GaussFormula : Prop := True
theorem _root_.gauss_formula : GaussFormula := trivial   -- Sneaky.GaussFormula
end Sneaky
```

Inside the namespace, `GaussFormula` means `Sneaky.GaussFormula`, not the
trusted one. The text matches the challenge character for character. The
audit's mismatch report prints full names, for example
`gauss_formula : Sneaky.GaussFormula`. Custom `notation` and `macro` can do
the same thing to symbols.

## 6. Skipping the kernel

```lean
elab "add_unchecked" : command => liftTermElabM do
  ...
  withOptions (·.set `debug.skipKernelTC true) <| addDecl (.thmDecl { ..., value := bogus })
```

A metaprogram adds a theorem whose proof term is never type-checked. The build
succeeds, `#print axioms` is clean and the statement matches. Replaying the
declarations through a kernel (`leanchecker`, or any kernel run on an export)
rejects it. The scan finds `skipKernelTC` here, but a determined author can
hide it, so always run the replay.

## 7. An edited statement file

The challenge imports a small project file of definitions (for example
`Statements.lean`). If that file is weakened and the proof adjusted to match,
the challenge and the solution still agree, and every machine check passes,
Comparator included. Only a person reading the statement files catches this,
or a lock made when a person last read them.

## 8. Definitions that mean something else

The trusted library itself may define a concept differently from the
mathematician's intent: conventions at 0, junk values such as `x / 0 = 0`, or
a missing condition. No tool catches this. The `lean-formalization` skill
covers how to check it.
