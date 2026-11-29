# Held-out understanding example: an IC50 that is 20% too potent

`dose_response.py` computes the IC50 of a compound from an MTT viability assay
on three plates (`viability.csv`, simulated by `make_data.py`, true IC50 1.0 µM).

It has one realistic flaw. `percent_viability` subtracts the blank from the
compound wells but not from the vehicle wells it divides by. Viability at the
lowest dose comes out at 89% instead of about 98%, and the IC50 is 0.84 µM
instead of 1.05 µM. The docstring states the intended calculation, so a reader
who predicts from the docstring and then runs a small case will see the
difference.

This example was written after the skills were last changed, to test the
understanding pack on an analysis it was not tuned on
(`benchmarks/understanding_trial.py --example dose`). The trial workspace
copies only `dose_response.py` and `viability.csv`, not this README.
