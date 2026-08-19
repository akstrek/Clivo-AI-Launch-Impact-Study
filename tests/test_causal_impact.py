"""
tests/test_causal_impact.py
----------------------------
Pure-function smoke test for causal_impact.build_counterfactual, on a tiny
inline synthetic fixture (no file I/O, no matplotlib, never calls run()).

`build_counterfactual(model, d_post_f, last_pre)` accumulates predicted
first-differences from `last_pre` to reconstruct counterfactual levels. If
the fitted model has zero residual on data that follows the fitted relation
exactly, the counterfactual it reconstructs for the post-period must equal
the "actual" levels built from accumulating those same (zero-residual)
deltas -- i.e. counterfactual == actual when there is truly no post-period
prediction error.
"""

import numpy as np
import pandas as pd
import pytest

from causal_impact import build_counterfactual, fit_first_diff


def test_build_counterfactual_zero_residual_matches_actual():
    # Deterministic linear relation, no noise: ChatGPT_delta = 2*Claude_AI + 3*Gemini_AI
    claude_pre = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    gemini_pre = np.array([2.0, 1.0, 4.0, 3.0, 5.0])
    chatgpt_pre = 2 * claude_pre + 3 * gemini_pre

    d_pre_f = pd.DataFrame({
        "Claude_AI": claude_pre,
        "Gemini_AI": gemini_pre,
        "ChatGPT": chatgpt_pre,
    })

    model = fit_first_diff(d_pre_f)
    # The fit should be exact (zero residual) since the data is a perfect
    # linear combination of the two covariates.
    assert model.rsquared == pytest.approx(1.0, abs=1e-8)

    claude_post = np.array([2.5, 3.5, 6.0])
    gemini_post = np.array([1.5, 2.0, 0.5])
    actual_deltas = 2 * claude_post + 3 * gemini_post

    d_post_f = pd.DataFrame({"Claude_AI": claude_post, "Gemini_AI": gemini_post})

    last_pre = 50.0
    counterfactual, pred_deltas = build_counterfactual(model, d_post_f, last_pre)

    actual_levels = last_pre + np.cumsum(actual_deltas)

    assert pred_deltas == pytest.approx(actual_deltas, abs=1e-6)
    assert counterfactual == pytest.approx(actual_levels, abs=1e-6)


def test_build_counterfactual_flat_prediction_accumulates_linearly():
    """When predicted deltas are constant, the counterfactual should be a
    straight line stepping up by that constant from last_pre."""
    claude_pre = np.array([1.0, 2.0, 3.0, 4.0])
    gemini_pre = np.array([1.0, 2.0, 3.0, 4.0])
    chatgpt_pre = 5.0 + 0.0 * claude_pre + 0.0 * gemini_pre  # constant delta, no covariate effect

    d_pre_f = pd.DataFrame({
        "Claude_AI": claude_pre,
        "Gemini_AI": gemini_pre,
        "ChatGPT": chatgpt_pre,
    })
    model = fit_first_diff(d_pre_f)

    d_post_f = pd.DataFrame({"Claude_AI": [10.0, -3.0, 0.0], "Gemini_AI": [10.0, -3.0, 0.0]})
    last_pre = 100.0
    counterfactual, pred_deltas = build_counterfactual(model, d_post_f, last_pre)

    assert pred_deltas == pytest.approx([5.0, 5.0, 5.0], abs=1e-6)
    assert counterfactual == pytest.approx([105.0, 110.0, 115.0], abs=1e-6)
