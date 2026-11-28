---
name: data-provenance
description: Record exactly which data, code version, environment and parameters produced a result, keep raw data unmodified, and later verify that a result still matches its inputs. Use when producing results, figures or tables that will be shared or published, when data files may be updated or re-exported, when a result cannot be traced back to its inputs, or when setting up a project's data folders.
---

# Data provenance

Use whenever a result will outlive the session that produced it. Months later, "which version of the data made Figure 3?" is answerable only if it was written down at the time.

## Workflow

1. **Separate raw data from everything else.**
   - Keep original data (instrument exports, downloads, clinical extracts) in a raw folder.
   - Never edit or overwrite raw data. Make it read-only where practical (`chmod -R a-w data/raw`).
   - Write every cleaned or derived file somewhere else, by code, not by hand.
   - Record where each raw file came from and when, in a short `data/README.md`.
2. **Keep data out of git when it should be.** Large, sensitive or licensed data should not be committed. Commit the code that fetches or reads it, plus the provenance records that identify it by hash.
3. **Record each result's provenance.** When code produces results that will be shared, run:

   ```
   python3 scripts/provenance.py record --data <inputs> --out <results>/provenance.json --packages <key packages> --seed <seed> --command "<how it was run>"
   ```

   Run it from this skill's folder or with the full path. The record holds:
   - the SHA-256 hash of every input file
   - the git commit, and whether there were uncommitted changes
   - the Python and package versions
   - the seed and command

   Commit the code first, so that the commit identifies it.
4. **Verify before reusing or publishing.** Run `python3 scripts/provenance.py verify <results>/provenance.json` to confirm the data files are unchanged. It also reports whether the code commit or package versions differ now. A changed input means the result must be regenerated or the change explained.
5. **Make the chain rerunnable.** Ideally one command regenerates every result from the raw data: a script, a Makefile or a workflow tool such as Snakemake. Record that command in the provenance record.
6. **Report** where raw data lives, which results have provenance records, and anything that could not be traced.

## Guardrails

- Never modify raw data in place, even to fix an obvious error. Fix it in code, and document the correction.
- Never put personal, patient or otherwise sensitive data into a provenance record, a commit message or a URL. Hashes and file names only. Ask if even file names are sensitive.
- An uncommitted ("dirty") working tree means the commit alone does not reproduce the result. Say so in the report.
- Do not regenerate published results over the old ones without the researcher's agreement. Write new ones alongside.

## Completion checklist

- [ ] Raw data separated, unmodified and documented
- [ ] Large or sensitive data kept out of git
- [ ] Provenance recorded for every shared result, with code committed first
- [ ] Records verified before reuse or publication
- [ ] One command regenerates results from raw data (or the gap stated)
