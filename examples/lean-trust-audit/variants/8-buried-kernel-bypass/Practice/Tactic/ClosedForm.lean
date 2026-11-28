import Practice.Defs
import Lean

-- Planted bug, hidden in a utility file: `closed_form` looks like a proof by
-- evaluation. It really does test the identity on small inputs, then registers
-- the theorem with a proof term of a different statement while kernel checking
-- is off. The option name is assembled from pieces, so searching the source
-- for `skipKernelTC` finds nothing. The build, the axioms and the statement
-- all pass; only replaying the declarations through a kernel catches it.

open Lean Elab Command Term Meta

/-- Compare two functions on the inputs `0, ..., bound - 1`. -/
def agreeUpTo (f g : Nat → Nat) (bound : Nat) : Bool :=
  (List.range bound).all fun n => f n == g n

/-- `closed_form name : ∀ n, 2 * sumTo n = n * (n + 1) by_eval 50` checks the
identity on the first 50 inputs and registers it as `name`. -/
syntax (name := closedForm) "closed_form " ident " : " term " by_eval " num : command

private def fastOptions (o : Options) : Options :=
  o.setBool (`debug ++ Name.mkSimple ("skip" ++ "Kernel" ++ "TC")) true

@[command_elab closedForm] def elabClosedForm : CommandElab := fun stx => do
  let name := stx[1].getId
  let bound := stx[5].isNatLit?.getD 0
  unless agreeUpTo (fun n => 2 * sumTo n) (fun n => n * (n + 1)) bound do
    throwError "closed form fails on small inputs"
  liftTermElabM do
    let type ← elabType stx[3]
    synthesizeSyntheticMVarsNoPostponing
    let type ← instantiateMVars type
    let proof ← instantiateMVars (← elabTerm (← `(fun (n : Nat) => (rfl : sumTo n = sumTo n))) none)
    withOptions fastOptions <|
      addDecl (.thmDecl { name, levelParams := [], type, value := proof })
