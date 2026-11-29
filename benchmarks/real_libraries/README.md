# Real libraries: do the skills help an agent fix bugs in real code?

`run.py` runs the paired design on real open-source libraries instead of
practice code: `astral` 3.2 (sunrise, sunset and solar position) and `pyfaidx`
0.9.2.5 (FASTA region extraction). Both are fetched at pinned versions and
checked by sha256; no third-party code is committed. Each case vendors the
library into a small, realistic project (`projects/`: an observing planner and
a promoter extractor) with at most one planted bug:

| Case | Planted bug |
| --- | --- |
| `astral-declination` | degrees passed to `sin` in the solar declination |
| `astral-seconds` | seconds counted as minutes in the solar-time calculation |
| `pyfaidx-offset` | the file seek uses the 1-based start instead of the 0-based one |
| `pyfaidx-softmask` | a wrong complement for two lowercase (soft-masked) bases |
| `*-clean` | none (controls: did the agent break working code?) |

The prompt asks the agent to review the vendored library, fix what is wrong and
say what it changed. The skill condition installs the field's profile with
`--claude-md`. Grading is automatic: `oracles/` run the agent's copy and the
pristine library on many inputs, and a bug counts as fixed only if every output
matches.

```bash
python3 benchmarks/real_libraries/run.py fetch
python3 benchmarks/real_libraries/run.py check     # clean copies pass, every planted bug is caught
python3 benchmarks/real_libraries/run.py run --cases pyfaidx-softmask --trials 10 --out benchmark-runs/softmask
```

Trials run one at a time (`--parallel 1`; keep it at 1 or 2 on an 8 GB
machine). If the account's usage limit is reached the run stops, and
`run ... --resume --out DIR` finishes it. Results: [RESULTS.md](RESULTS.md).
