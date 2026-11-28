"""Template for property-based tests of a scientific function, using Hypothesis.

Copy into your project's tests folder as test_properties.py, replace `simulate_step` and the
properties with your own, and delete what does not apply. Requires
`pip install hypothesis` (ask before adding the dependency).
"""
import math

from hypothesis import example, given, settings, strategies as st

# from mymodel import simulate_step   # the function under test


def simulate_step(masses, dt):
    """Placeholder: returns the masses unchanged. Replace with the real import."""
    return list(masses)


masses = st.lists(st.floats(min_value=0, max_value=1e6, allow_nan=False), min_size=1, max_size=100)
time_steps = st.floats(min_value=1e-6, max_value=1.0)


@settings(max_examples=200, deadline=None)
@given(masses, time_steps)
@example([0.0], 1e-6)  # keep minimal failing inputs here once found
def test_total_mass_is_conserved(m, dt):
    after = simulate_step(m, dt)
    assert math.isclose(sum(after), sum(m), rel_tol=1e-12, abs_tol=1e-12 * len(m))


@given(masses, time_steps)
def test_masses_stay_nonnegative(m, dt):
    assert all(x >= 0 for x in simulate_step(m, dt))


@given(masses, time_steps)
def test_order_of_inputs_does_not_matter(m, dt):
    assert sorted(simulate_step(m, dt)) == sorted(simulate_step(list(reversed(m)), dt))


@given(masses, time_steps, st.floats(min_value=0.5, max_value=2.0))
def test_scaling_all_masses_scales_the_result(m, dt, k):
    scaled = simulate_step([k * x for x in m], dt)
    expected = [k * x for x in simulate_step(m, dt)]
    assert all(math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12) for a, b in zip(scaled, expected))
