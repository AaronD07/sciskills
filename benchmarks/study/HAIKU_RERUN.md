# The pilot's native tasks with Claude Haiku 4.5

The pilot found no difference with Sonnet 5.5: every native task passed at
baseline. We reran the four native tasks with a weaker model to see whether the
skills help once there is room to improve. Everything else matches the pilot:
the same prompt header, task text, skill texts as studied, no tools, one reply,
the same sandboxed scorer. There were 5 repetitions per task and condition, run
one at a time (`haiku_rerun.py`).

| Task | Baseline (strict) | Skill (strict) | Baseline (code from reply) | Skill (code from reply) |
| --- | --- | --- | --- | --- |
| contract | 0/5 | 0/5 | 4/5 | 4/5 |
| subjects | 3/5 | 2/5 | 5/5 | 5/5 |
| comparison | 2/5 | 2/5 | 5/5 | 5/5 |
| claims | 1/5 | 2/5 | 5/5 | 5/5 |
| **all** | **6/20** | **6/20** | **19/20** | **19/20** |

Full passes (all 8 checks). "Strict" is the pilot's rule: the reply must be bare
Python. Haiku wrapped its code in a Markdown fence or added an explanation in 27
of 40 replies, and the strict rule scores those as failures. "Code from reply"
grades the code inside the reply's fenced block instead.

**No difference.** Even Haiku gets these tasks right almost every time without
help, so they cannot show what a skill adds. The strict scores mostly measure
whether the model followed the output format, which it did equally badly in
both conditions. The tasks state the scientific contract plainly and include
the faulty code, which makes the bug easy to find. The studies where the
skills did make a difference (`../lean_proofs`, `../real_libraries`,
`../understanding`) gave the agent a larger codebase, no hint of what was
wrong, or knowledge it doesn't have by default.
