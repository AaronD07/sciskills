# A library of known answers

Exact results that make good tests for scientific code. Each entry gives a case
whose answer you can write down without the code under test, and the kind of
bug it exposes. Use the simplest one that exercises the code path you care about.

## Ordinary differential equations

| Problem | Exact answer | Exposes |
| --- | --- | --- |
| Exponential decay y′ = −ky, y(0) = y₀ | y(t) = y₀ e^(−kt) | sign errors, unit mix-ups in k or t, order of the integrator (`convergence-testing`) |
| Logistic growth y′ = ry(1 − y/K) | y(t) = K / (1 + ((K − y₀)/y₀) e^(−rt)) | saturation handled wrongly, stiffness near K |
| Harmonic oscillator x″ = −ω²x, x(0) = 1, x′(0) = 0 | x(t) = cos ωt; energy ½x′² + ½ω²x² = ½ω² constant | energy drift (non-symplectic integrators), period errors |
| Kepler two-body orbit | energy and angular momentum conserved; period T = 2π√(a³/GM) | conservation, timestep control |
| Lotka–Volterra x′ = ax − bxy, y′ = −cy + dxy | V = dx − c ln x + by − a ln y is constant | long-time drift of the invariant |
| Linear system y′ = Ay | y(t) = e^(At) y₀ (eigen-decomposition for diagonalisable A) | coupling and indexing between components |

## Partial differential equations

| Problem | Exact answer | Exposes |
| --- | --- | --- |
| 1-D heat equation uₜ = D uₓₓ, point source | Gaussian with variance 2Dt; total heat conserved | diffusion coefficient units, boundary leaks |
| Advection uₜ + c uₓ = 0, periodic | u(x, t) = u₀(x − ct) | numerical diffusion, CFL violations |
| Poisson with a manufactured solution: choose u, compute f = −Δu | the chosen u | discretisation order, boundary handling |
| Wave equation with fixed ends | standing modes sin(nπx/L) cos(nπct/L) | dispersion, frequency errors |

The method of manufactured solutions works for any PDE solver: pick a smooth u,
compute the source term that makes it exact, solve, and measure the error as the
grid is refined.

## Integrals and sums

| Case | Exact answer | Exposes |
| --- | --- | --- |
| ∫₀¹ xⁿ dx | 1/(n + 1) | quadrature order (trapezoid is exact for n ≤ 1, Simpson for n ≤ 3) |
| ∫₀^π sin x dx | 2 | endpoints and grid off-by-one |
| ∫ Gaussian over the real line | √(2π)σ | truncation of infinite ranges |
| Σₖ₌₁ⁿ k | n(n + 1)/2 | loop bounds, 0- or 1-based indexing |
| Geometric series Σ rᵏ, k = 0…n−1 | (1 − rⁿ)/(1 − r) | accumulation error, r near 1 |

## Statistics and data analysis

| Case | Exact answer | Exposes |
| --- | --- | --- |
| Mean and sample variance of [2, 4, 4, 4, 5, 5, 7, 9] | mean 5, population variance 4, sample variance 32/7 | `ddof` confusion |
| Linear regression on points exactly on y = 2x + 1 | slope 2, intercept 1, R² = 1 | axis swaps, intercept handling |
| Constant data | variance 0, correlation undefined | division by zero, NaN handling |
| Two identical groups | t = 0, p = 1 | sign and labelling of groups |
| Shuffled labels | performance at chance level | leakage (`stats-sanity`): above-chance accuracy on shuffled labels means information is leaking |
| A sample from a known distribution (seeded) | mean within a few standard errors of the true value | biased estimators, wrong normalisation |
| Binomial(n, p) | mean np, variance np(1 − p) | simulation and counting errors |
| Random walk with step variance σ² | variance after n steps nσ² | correlated steps, wrong scaling |

## Physics and chemistry

| Case | Exact answer | Exposes |
| --- | --- | --- |
| Projectile without drag | range v² sin 2θ / g; maximum at 45° | degrees versus radians, g units |
| Ideal gas | pV = nRT; 1 mol at 273.15 K and 101,325 Pa fills 22.414 L | R in the wrong units, Celsius in place of kelvin |
| Hydrogen atom energy levels | −13.6 eV / n² | Hartree/eV conversion, reduced mass |
| First-order kinetics half-life | t½ = ln 2 / k | ln versus log10 |
| Blackbody peak (Wien) | λ_max T ≈ 2.898 × 10⁻³ m K | per-wavelength versus per-frequency forms |
| Equilibrium with ΔG = 0 | K = 1 | sign conventions, kT units |

## Genomics and sequences

| Case | Exact answer | Exposes |
| --- | --- | --- |
| Reverse complement of `ACGTNacgtn` | `nacgtNACGT` | complement tables, soft-masked (lowercase) bases |
| BED interval `chr1 999 1000` | the single base at 1-based position 1000 | 0- or 1-based conversion (`genomics-pitfalls`) |
| GC content of `GGCC` / `AATT` | 1.0 / 0.0 | N handling, empty input |
| A read identical to the reference | 0 mismatches, CIGAR `nM` | off-by-one in alignment parsing |

## How to use one

1. Choose the case nearest to what the code does, with the code path you are worried about switched on.
2. Write the expected value from the formula, with its source, in the test.
3. Choose tolerances from the method's accuracy (`convergence-testing`) and float precision (`floating-point-hygiene`), not from the observed error.
4. Check the test fails on a deliberately broken version (swap degrees and radians, drop a factor of 2) before trusting it.
