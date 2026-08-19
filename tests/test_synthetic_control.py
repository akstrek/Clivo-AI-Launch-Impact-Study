"""
tests/test_synthetic_control.py
---------------------------------
Pure-function smoke test for synthetic_control._synth_weights, on a tiny
inline synthetic fixture (no file I/O, no matplotlib, never calls run()).

Constructs a treated series that is an EXACT 0.5/0.5 convex combination of
two donor series, and checks the SLSQP-recovered weights land at [0.5, 0.5]
within tolerance. SLSQP can return tiny negative weights (e.g. -1e-10) at
convergence even on a well-posed convex problem, so the sum/non-negativity
checks use tolerances rather than exact `== 1` / `>= 0`, per the plan's
explicit edge case.
"""

import numpy as np
import pytest

from synthetic_control import _synth_weights


def test_synth_weights_recovers_exact_half_half_mix():
    rng = np.random.default_rng(7)
    donor1 = rng.uniform(10, 20, size=12)
    donor2 = rng.uniform(30, 50, size=12)
    Z_donors = np.column_stack([donor1, donor2])
    Z_treated = 0.5 * donor1 + 0.5 * donor2

    w = _synth_weights(Z_treated, Z_donors)

    assert w == pytest.approx([0.5, 0.5], abs=1e-3)
    assert w.sum() == pytest.approx(1.0, abs=1e-3)
    assert (w >= -1e-9).all()


def test_synth_weights_recovers_lopsided_mix():
    rng = np.random.default_rng(11)
    donor1 = rng.uniform(0, 10, size=15)
    donor2 = rng.uniform(0, 10, size=15)
    donor3 = rng.uniform(0, 10, size=15)
    Z_donors = np.column_stack([donor1, donor2, donor3])
    true_w = np.array([0.7, 0.2, 0.1])
    Z_treated = Z_donors @ true_w

    w = _synth_weights(Z_treated, Z_donors)

    assert w == pytest.approx(true_w, abs=1e-3)
    assert w.sum() == pytest.approx(1.0, abs=1e-3)
    assert (w >= -1e-9).all()
