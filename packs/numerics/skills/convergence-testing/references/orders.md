# Theoretical orders of common methods

| Method | Order (global error ∝ h^p) |
| --- | --- |
| Forward or backward Euler | 1 |
| Explicit midpoint, Heun, trapezoidal rule (ODE) | 2 |
| Classic Runge–Kutta (RK4) | 4 |
| Velocity Verlet, leapfrog | 2 |
| Adaptive RK45 (as `solve_ivp` default) | controlled by `rtol` and `atol`, not h; study the tolerance instead |
| Trapezoidal rule (quadrature) | 2 |
| Simpson's rule | 4 |
| Gauss–Legendre with n points | exact for degree 2n−1; spectral for smooth integrands |
| Forward difference f′ ≈ (f(x+h) − f(x)) / h | 1 |
| Centred difference f′ ≈ (f(x+h) − f(x−h)) / 2h | 2 |
| Second-order centred Laplacian | 2 |
| Linear finite elements (L² error) | 2 |
| Monte Carlo with N samples | error ∝ N^(-1/2) (use N, not h) |

## Where orders go missing

- One-sided or first-order boundary conditions in an otherwise second-order scheme.
- Source terms or forcing evaluated at the start of the step instead of the midpoint.
- Interpolating input data linearly into a high-order method.
- Non-smooth solutions (shocks, kinks, discontinuous coefficients) reduce the order near the non-smoothness.
- Using a fixed number of iterations of an inner solver whose error does not shrink with h.
- Output written at the nearest step rather than the requested time.
