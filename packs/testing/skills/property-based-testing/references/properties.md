# Property catalog for scientific code

| Family | Property | Example |
| --- | --- | --- |
| Conservation | A quantity is unchanged by the operation | Total mass after a reaction step equals mass before; a probability vector still sums to 1; a resampling keeps the number of particles |
| Symmetry | Reordering or relabelling inputs changes the output in a known way | Pairwise distance matrix is symmetric; a sum over particles does not depend on their order; swapping two species swaps their concentrations |
| Invariance | A transformation of the input leaves the output unchanged | Energy is unchanged by translating every coordinate; a classifier's probability is unchanged by reordering features consistently |
| Equivariance | Transforming the input transforms the output the same way | Rotating a molecule rotates its computed dipole; shifting a signal in time shifts its peak |
| Scaling | Multiplying an input by k multiplies the output by k^p | Doubling all masses doubles kinetic energy; doubling length scale quadruples area |
| Units | Changing units consistently changes the output by the conversion factor | Computing in metres and in kilometres gives results that differ by exactly 1000 |
| Monotonicity | Increasing an input never decreases the output | Cumulative distribution functions; dose–response under the model's assumptions; penalty terms |
| Bounds | Outputs stay in their physical range | Probabilities in [0, 1]; concentrations and variances ≥ 0; correlation coefficients in [−1, 1] |
| Round-trip | An operation followed by its inverse returns the input | Parse then format a file; Fourier transform then inverse; convert units and back; encode then decode |
| Idempotence | Applying twice equals applying once | Normalization; deduplication; projection onto a constraint set |
| Reference agreement | A fast implementation matches a slow, obvious one | Vectorized versus loop version; sparse versus dense; optimized kernel versus textbook formula |
| Limiting case | A special input gives a known exact answer | Zero rate gives no decay; zero noise gives the deterministic result; one particle gives the single-body solution |

## Writing good strategies (Hypothesis)

```python
from hypothesis import strategies as st
finite = st.floats(min_value=-1e6, max_value=1e6, allow_nan=False, allow_infinity=False)
positive = st.floats(min_value=1e-9, max_value=1e9)
probability = st.floats(min_value=0, max_value=1)
vectors = st.lists(finite, min_size=1, max_size=50)
```

- Exclude NaN and infinity only if the code rejects them explicitly; otherwise test that it does.
- Bound magnitudes to what the science uses; extremely large floats mostly test overflow.
- Use `hypothesis.extra.numpy.arrays` for NumPy arrays with controlled shapes and dtypes.
- Use `assume(...)` sparingly; filtering too much makes Hypothesis give up.
