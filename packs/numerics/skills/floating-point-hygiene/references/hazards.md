# Floating-point hazards

## Precision

| Type | Significant decimal digits | Largest finite value | Spacing near 1 (machine epsilon) |
| --- | --- | --- | --- |
| float16 | about 3 | 65,504 | 9.8e-4 |
| float32 | about 7 | 3.4e38 | 1.2e-7 |
| float64 | about 16 | 1.8e308 | 2.2e-16 |

| Integer type | Range |
| --- | --- |
| uint8 | 0 to 255 |
| int16 | -32,768 to 32,767 |
| int32 | about ±2.1e9 |
| int64 | about ±9.2e18 |

NumPy integer arithmetic on arrays wraps around without an error or warning: `np.array([250], dtype=np.uint8) + 10` is `array([4], dtype=uint8)`.
Summing a `uint8` image with `.sum()` is usually safe, because NumPy promotes the
accumulator. Elementwise arithmetic on two `uint8` arrays is not.

## Catastrophic cancellation

Subtracting two nearly equal numbers keeps their absolute error but loses their
leading digits, so the relative error of the result is large.

| Unstable | Stable |
| --- | --- |
| `np.log(1 + x)` for small x | `np.log1p(x)` |
| `np.exp(x) - 1` for small x | `np.expm1(x)` |
| `np.sqrt(x**2 + y**2)` (overflow for large values) | `np.hypot(x, y)` |
| `mean(x**2) - mean(x)**2` | `np.var(x)`, or Welford's algorithm |
| `(-b + sqrt(b*b - 4*a*c)) / (2*a)` when `b*b >> 4ac` | `q = -(b + copysign(sqrt(disc), b)) / 2`, roots `q/a` and `c/q` |
| `1 - np.cos(x)` for small x | `2 * np.sin(x / 2) ** 2` |
| `np.log(np.sum(np.exp(x)))` | `scipy.special.logsumexp(x)` |

## Summation

- A Python loop with `total += x` accumulates error roughly in proportion to the number of terms.
- `np.sum` uses pairwise summation, which is much better.
- `math.fsum` is exact to rounding.
- Adding small numbers to a large running total loses them entirely once they fall below its spacing. Sort ascending, or use compensated (Kahan) summation.

## Comparisons

- `0.1 + 0.2 == 0.3` is false.
- `x == float("nan")` is always false, even when `x` is NaN. Use `math.isnan`.
- `math.isclose(a, b)` defaults to `rel_tol=1e-9` and `abs_tol=0`, so comparing against 0 needs `abs_tol`.
- `np.isclose(a, b)` defaults to `rtol=1e-5` and `atol=1e-8`. The absolute part dominates for small values, so values of size 1e-10 all compare as "close" to 0 and to each other.

## Reproducibility

The same code can give slightly different floating-point results with a different
number of threads, a different BLAS (OpenBLAS, MKL, Accelerate), a GPU, or a
compiler that fuses multiply-adds. Tests should compare with tolerances, and
reports should say which environment produced the numbers (`pin-the-environment`).
