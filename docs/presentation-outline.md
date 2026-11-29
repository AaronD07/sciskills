# Presentation outline (20 minutes)

The showcase page (`site/showcase/`) follows this order; each part can be one or
two slides, or the page itself can be presented.

| Time | Part | Content | Demo or figure |
| --- | --- | --- | --- |
| 0:00–2:00 | Hook | November 2026: a Lean proof of the Riemann Hypothesis, 17 million lines, checked by six verifiers, read by no one. What does it mean to trust something nobody understands? | The Proof Atlas spine |
| 2:00–4:00 | Problem | Scientists use AI agents to write research code. The dangerous bugs print reasonable numbers: degrees into `sin`, a 0-based offset, leakage. Researchers can't read every line. | Three one-line bugs from `benchmarks/real_libraries` |
| 4:00–7:00 | What we built | Skills with instructions, checking scripts, hooks and a reviewer subagent, in packs with field profiles and a router. Install what your field needs; the agent finds the rest. | `install.py --profile biology --claude-md` and the generated router |
| 7:00–11:00 | Does it work? | Paired trials with the rubric fixed in advance, null results included. Sonnet: no difference on small projects. Haiku: 13/14 fake proofs caught vs 1/17. Real libraries: no difference until routing was fixed, then a soft-masking bug fixed 9/15 vs 0/15 (never by a baseline in 20 tries). Held-out IC50: corrected value given 3/8 vs 0/8; analysis run 8/8 vs 0/8. | Evidence charts |
| 11:00–15:00 | Understanding | Correct is necessary; understood is the point. Proof Atlas; the multiverse (3.5–8.3%, truth 10.5%); teach-back finding a real bug; explain-a-change. | Live: `decisions.py multiverse`, `teachback.py`, the Proof Atlas |
| 15:00–17:00 | Lessons | Skills don't help if never loaded (the pointer) or never routed to (FASTA); agents that ask must not stall (3/8 → 0/8 after the router fix); tools must refuse to destroy evidence (the lock); teach-back is only as sharp as the stated intent (the IC50 docstring); strong models need skills less on small code. | Rounds table |
| 17:00–19:00 | Why it lasts | Correctness checks get absorbed into models; the need for human understanding does not. | Thesis slide |
| 19:00–20:00 | Close | Repo, the Atlas link, what is next (full RH audit on a 64 GB machine, more fields, user study). | |

## Live demos that take under 10 seconds

```bash
python3 packs/understanding/skills/proof-atlas/scripts/lean_map.py PATH/TO/grh-compact --explain star_inequality
python3 packs/understanding/skills/decision-ledger/scripts/decisions.py multiverse examples/understanding/growth_analysis.py \
  --vary LOG_PHASE_MIN_OD=0.02,0.05,0.1 --vary LOG_PHASE_MAX_OD=0.2,0.4,0.8 --metric slowdown_percent
python3 examples/lean-trust-audit/demo.py --only 5
python3 packs/bio/skills/genomics-pitfalls/scripts/genomics_check.py examples/genomics/*.bed examples/genomics/*.vcf --build hg19
```

## Questions to expect

- *Isn't this just prompting?* The skills ship scripts that give a definite result, hooks that enforce rules outside the model, and a subagent with a fresh context. The trials compare the same prompt with and without them.
- *Do strong models need it?* Less, on small code (rounds 1–2). The gap appears with weaker models, larger code, and knowledge an agent lacks, such as which checkers exist.
- *Isn't the soft-mask result tuned to the test?* Yes, and we say so: the check was added after round 1. What it shows is that one sentence of field knowledge, reached through the right route, takes a bug from never fixed to usually fixed. The IC50 analysis is the held-out test, written after the last skill change.
- *Why trust your grading?* Lean rubrics were written before the runs; the real-library trials are graded by an oracle against the pristine library, with no human judgement. The understanding trials were graded by reading every answer against a rubric fixed in advance; a second reader would strengthen them.
