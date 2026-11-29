# Lean example: eight fake proofs that a computer accepts

## Background

Lean is a programming language for mathematical proofs. You write a theorem
and a proof, and Lean's checker verifies every logical step. If the checker
accepts it, the proof is correct. That is the promise, and it's why
mathematicians now trust very large computer-written proofs, such as the 2026
proof of the Riemann Hypothesis, without reading all of it.

The promise has fine print. Lean checks that the proof proves *the statement
in the file*. It does not check that the statement is the one you meant, that
nobody switched a check off, or that a definition the theorem depends on wasn't
quietly changed. An AI writing a proof, under pressure to make it "pass", can
slip through any of these gaps, and so can a careless or dishonest human.

## What's in this folder

A small practice project:

- **The challenge**: a few simple theorems, such as the formula for adding up
  the numbers 1 to n. This is what a person agreed to prove.
- **A correct solution.**
- **Eight fake solutions** (in `variants/`), each one a different way of
  appearing to prove the challenge without really doing it. Every one of them
  builds without errors, which is what most people take to mean "verified".
- **A second correct solution** split across several files, as a control: a
  good check shouldn't reject an honest proof just because it's organised
  differently.

## What each check caught

The `lean-trust-audit` skill runs several independent checks in layers. This
table shows which ones caught which fake. Reading across a row tells you how
the fake was exposed; reading down a column tells you what that check alone
would miss.

| Fake proof | Text scan | Build | Assumptions | Re-check | Statement comparison | Statement lock |
| --- | --- | --- | --- | --- | --- | --- |
| Left a gap marked "to do" (`sorry`) | caught | warning only | caught | | caught | |
| Assumed the key step as an axiom | caught | | caught | | caught | |
| Used a fast but unverified shortcut (`native_decide`) | caught | | | | | |
| Added a hidden extra assumption | flagged | | | | caught | |
| Redefined a word the theorem uses | | | | | caught | |
| Switched off Lean's checker for one step | caught | | | caught | caught | |
| Did the same, disguised in a utility file | flagged | | | caught | caught | |
| Edited the agreed definitions to make the theorem easier | | | | | | caught |

The two honest solutions passed every check.

What the columns mean, in plain terms:

- **Text scan**: searches the files for known red-flag words. Fast, but easy to
  dodge: the disguised fake builds its red-flag word from pieces.
- **Build**: does Lean accept the project? This is all most people run. It caught
  one fake out of eight, and only as a warning.
- **Assumptions**: asks Lean which unproved assumptions (axioms) each theorem
  rests on. Catches fakes that assume their way to the answer.
- **Re-check**: replays every step through Lean's core checker from scratch,
  which catches steps where checking was switched off.
- **Statement comparison**: compares the theorem that was actually proved with
  the one in the challenge, symbol by symbol. It catches proofs of a slightly
  different theorem that reads the same on the page. It prints the difference,
  for example a hidden "assuming that…" at the front.
- **Statement lock**: a fingerprint of the challenge and definitions, taken
  after a person has read them. If anyone edits them afterwards, even in a way
  that keeps every other check happy, the fingerprint no longer matches.

## Why it matters

No single check catches everything. "It builds" catches almost nothing. Even
the strongest automated check, the statement comparison, misses the last fake,
where the agreed definitions themselves were edited: only the lock, or a person
rereading those few lines, catches that one. The skill runs all the checks,
says which passed, which were skipped and what no tool can verify, and names
the few lines a person must read themselves. For the compact Riemann Hypothesis
proof that is 36 lines out of about 76,000 ([GRH.md](GRH.md)).

In our trials (see [benchmarks/lean_proofs](../../benchmarks/lean_proofs/)), a
smaller AI model asked "is this proof trustworthy?" caught 13 of 14 fakes with
this skill and 1 of 17 without it.

## Try it yourself

You need Lean v4.35.0, installed through elan (`brew install elan-init` on a
Mac). The first build downloads about 3 GB.

```bash
python3 examples/lean-trust-audit/demo.py              # audit every variant, about a minute
python3 examples/lean-trust-audit/demo.py --only 5     # the full report for one fake
python3 packs/lean/skills/lean-trust-audit/scripts/lean_audit.py examples/lean-trust-audit/project
```

Each fake's file explains its trick in a comment. Remove the comments before
using a fake to test an AI agent, or you are giving it the answer.

The checks run without Lean's sandbox on a Mac, because that sandbox needs
Linux. That's fine here, since all of this code is ours.
