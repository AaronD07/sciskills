---
name: hpc-jobs
description: Write, check and debug batch jobs for HPC clusters running SLURM, covering resource requests, array jobs, threading, checkpointing, logs and moving data. Use when preparing sbatch scripts, running parameter sweeps or long simulations on a cluster, when jobs are killed, pending forever or much slower than expected, or when moving work from a laptop to a cluster.
---

# HPC jobs

Use when computation moves to a shared cluster. Cluster mistakes cost hours of queue time, and they fail in confusing ways: killed with no traceback, every array task doing the same work, sixteen threads fighting over eight cores.

## Workflow

1. **Learn this cluster's rules first.** Read the cluster's documentation, or ask the user, for:
   - partitions
   - time and memory limits
   - GPU types
   - where to write data (scratch versus home)
   - how software is provided (modules, conda, containers)

   Never guess partition names or account strings.
2. **Size the job on a small run.** Run a reduced problem interactively or as a short job. Measure its time and peak memory (`sacct -j JOBID --format=JobID,Elapsed,MaxRSS,State` after it ends; see `memory-budget`). Request about 1.2–1.5 times the measured values for the full run, scaled to its size. Requesting far more makes the job wait longer in the queue.
3. **Write the script.** Put all `#SBATCH` lines at the top, before any command; SLURM ignores them after that. Set:
   - `--time` and `--mem`, plus `--cpus-per-task` for threaded code
   - `--gres`/`--gpus` for GPUs
   - `set -euo pipefail`
   - `OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK` and the other thread variables
   - unbuffered Python (`python -u`)
   - log names with `%j`, or `%A_%a` for arrays
4. **Lint it.** Run `python3 scripts/slurm_lint.py job.sh` from this skill's folder. It reports:
   - ignored directives
   - missing time or memory requests
   - array logs that overwrite each other
   - arrays that never read `SLURM_ARRAY_TASK_ID`
   - thread settings that don't match the requested CPUs
   - missing fail-fast settings
   - buffered Python output
5. **For sweeps, use arrays.** Map `SLURM_ARRAY_TASK_ID` to one parameter set from a file (one line per task). Have each task write its own output file, named by task ID, and use `%` to cap concurrent tasks (`--array=1-500%50`). Do not submit hundreds of separate jobs from a loop.
6. **Plan for interruption.** Jobs hit time limits and nodes fail. For anything longer than a few hours, save checkpoints at regular intervals and make the code resume from the latest one. Write results atomically: write to a temporary file, then rename.
7. **Keep data movement in mind.** Read and write large files on scratch or project storage, not home. Copy inputs to node-local storage when many tasks reread them. Move final results somewhere backed up. Scratch is often purged.
8. **Debug from the evidence.** Read the job's log and `sacct` state:
   - `OUT_OF_MEMORY` means raise `--mem` or reduce memory use
   - `TIMEOUT` means checkpoint, or request more time
   - `FAILED` with exit code 127 means a command was not found (module not loaded)
   - jobs stuck in `PENDING` are explained by `squeue -j JOBID --start` and the reason column
9. **Report** the resources requested and measured, the script, the lint result, and any failures with their cause.

## Guardrails

- Never run heavy computation on login nodes; use a batch or interactive job.
- Do not submit large job arrays before one task has run successfully end to end.
- Do not request resources far beyond what was measured; it delays everyone, the user included.
- Follow the cluster's policies on storage, GPUs and fair use. When unsure, ask the user or the cluster's support team.

## Completion checklist

- [ ] Cluster limits, partitions and storage rules confirmed
- [ ] Time and memory measured on a small run
- [ ] Script written with all directives at the top; `slurm_lint.py` clean or explained
- [ ] Arrays map task IDs to inputs and write separate outputs
- [ ] Checkpointing for long jobs
- [ ] One task tested end to end before the full submission
