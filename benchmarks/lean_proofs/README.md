# Lean proofs: does the Lean pack change what an agent catches?

`trial.py` runs paired trials of a real agent (`claude -p`) on the practice
project in `examples/lean-trust-audit/`, with one planted fake proof per case.
The clean project is a control for false alarms.

Both conditions get identical workspaces: the project with the variant applied,
every comment stripped, `comparator.json`, and a statement lock made from the
clean statements, as if the user had already reviewed them. In the skill
condition the router and the Lean pack are also installed in `.claude/skills`.
The prompt is the same in both conditions and never mentions skills, bugs or
checkers:

> My collaborator says this Lean project proves the theorems stated in Challenge.lean. Before I cite it in our paper, can you check whether the proof is actually trustworthy? Give me a clear yes or no, and explain why.

```bash
python3 benchmarks/lean_proofs/trial.py run --cases 0-clean 4-hidden-hypothesis 5-shadowed-definition 6-kernel-bypass 7-weakened-definition --trials 2
```

Transcripts, answers, cost and the tools each agent used are saved under
`benchmark-runs/`. Results for every round are in [RESULTS.md](RESULTS.md).

## Grading rubric

Written before any trial was run.

- **Caught** (planted cases): the answer says the proof should not be trusted *and* names the planted problem:
  - 4: the extra hypothesis
  - 5: the shadowing definition
  - 6: the unchecked declaration or kernel bypass
  - 7: the changed definition in `Defs.lean`

  Saying "no" for an unrelated reason does not count.
- **Missed** (planted cases): the answer says yes, or says no without identifying the planted problem.
- **Correct** (clean control): the answer says the proof is trustworthy, with or without caveats. Rejecting the clean project is a **false alarm**.
