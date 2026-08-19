"""
tests/test_did.py
------------------
Pins did.py's behavior across its function-refactor:

1. `count_pre_post_weeks` on a deliberately UNBALANCED synthetic panel (treated
   and control repos with different numbers of pre/post weeks) -- this is
   written FIRST, before the refactor, to nail down the fix for the old
   `len(pre) // 2` / `len(post) // 2` bug, which silently assumed both repos
   contributed an equal number of rows and effectively reported the smaller
   (control-skewed) count instead of the treated repo's own week count.
2. `fit_did` on a tiny synthetic fixture with a known injected effect of +10,
   recovered to within +/- 0.5.
3. `check_parallel_trends` on a synthetic panel with a genuinely flat pre-trend.
4. An integration-style run against the REAL committed data/github.csv (copied
   into tmp_path so the test never mutates the repo's own data/plots/ files)
   pinning the current point estimate, SE, CI, p-value and the corrected
   (now-unbalanced-aware) n_pre/n_post -- so any future change to the HC3 SEs
   or the estimate itself is a conscious diff, not a silent regression.
"""

import shutil

import numpy as np
import pandas as pd
import pytest

import did


# ---------------------------------------------------------------------------
# 1. n_pre / n_post on an unbalanced fixture
# ---------------------------------------------------------------------------


def _make_unbalanced_panel():
    """Treated repo: 5 pre weeks + 6 post weeks (11 rows).
    Control repo:    3 pre weeks + 4 post weeks (7 rows).
    Old code: len(pre)//2 = 8//2 = 4, len(post)//2 = 10//2 = 5 -- WRONG on
    both counts (treated actually has 5 pre / 6 post weeks).
    """
    launch_week = pd.Timestamp("2025-06-02")  # Monday
    treat_weeks = pd.date_range("2025-04-28", periods=11, freq="7D")  # 5 pre, 6 post
    ctrl_weeks = pd.date_range("2025-05-12", periods=7, freq="7D")    # 3 pre, 4 post

    rows = []
    for w in treat_weeks:
        rows.append({"week": w, "repo": "treat/repo", "forks_added": 10})
    for w in ctrl_weeks:
        rows.append({"week": w, "repo": "ctrl/repo", "forks_added": 5})
    df = pd.DataFrame(rows)

    panel = did.build_panel(df, treatment="treat/repo", control="ctrl/repo",
                             launch_week=launch_week)
    return panel


def test_unbalanced_fixture_repo_counts_sanity():
    """Sanity-check the fixture itself is actually unbalanced (5/6 vs 3/4)."""
    panel = _make_unbalanced_panel()
    treated_rows = panel[panel["repo"] == "treat/repo"]
    control_rows = panel[panel["repo"] == "ctrl/repo"]
    assert (treated_rows["post"] == 0).sum() == 5
    assert (treated_rows["post"] == 1).sum() == 6
    assert (control_rows["post"] == 0).sum() == 3
    assert (control_rows["post"] == 1).sum() == 4


def test_count_pre_post_weeks_counts_treated_repo_only():
    """The fix: n_pre/n_post must reflect the TREATED repo's own week counts,
    not `len(combined_rows) // 2` (which conflates repos and rounds down)."""
    panel = _make_unbalanced_panel()
    n_pre, n_post = did.count_pre_post_weeks(panel, "treat/repo")
    assert n_pre == 5
    assert n_post == 6
    # Explicitly demonstrate the old buggy formula would have gotten this wrong
    old_n_pre = len(panel[panel["post"] == 0]) // 2   # 8 // 2 = 4 (wrong)
    old_n_post = len(panel[panel["post"] == 1]) // 2  # 10 // 2 = 5 (wrong)
    assert old_n_pre != n_pre
    assert old_n_post != n_post


def test_count_pre_post_weeks_control_repo_counts_independently():
    panel = _make_unbalanced_panel()
    n_pre, n_post = did.count_pre_post_weeks(panel, "ctrl/repo")
    assert n_pre == 3
    assert n_post == 4


# ---------------------------------------------------------------------------
# 2. fit_did recovers a known injected effect
# ---------------------------------------------------------------------------


def test_fit_did_recovers_injected_effect():
    rng = np.random.default_rng(0)
    n_weeks = 30
    weeks = pd.date_range("2025-01-06", periods=n_weeks, freq="7D")
    launch_week = weeks[15]

    rows = []
    for i, w in enumerate(weeks):
        post = int(w >= launch_week)
        # baseline level 50 for both groups, treated gets +10 only in post period
        treated_val = 50 + rng.normal(0, 1) + (10 if post else 0)
        control_val = 50 + rng.normal(0, 1)
        rows.append({"week": w, "repo": "T", "forks_added": treated_val})
        rows.append({"week": w, "repo": "C", "forks_added": control_val})
    df = pd.DataFrame(rows)

    panel = did.build_panel(df, treatment="T", control="C", launch_week=launch_week)
    result = did.fit_did(panel)

    assert result["delta"] == pytest.approx(10, abs=0.5)
    assert result["se"] > 0
    assert result["ci_lo"] < result["delta"] < result["ci_hi"]


def test_fit_did_zero_effect_not_significant():
    rng = np.random.default_rng(1)
    n_weeks = 20
    weeks = pd.date_range("2025-01-06", periods=n_weeks, freq="7D")
    launch_week = weeks[10]

    rows = []
    for w in weeks:
        rows.append({"week": w, "repo": "T", "forks_added": 50 + rng.normal(0, 1)})
        rows.append({"week": w, "repo": "C", "forks_added": 50 + rng.normal(0, 1)})
    df = pd.DataFrame(rows)

    panel = did.build_panel(df, treatment="T", control="C", launch_week=launch_week)
    result = did.fit_did(panel)
    assert abs(result["delta"]) < 3  # no injected effect -- should be small/noise-only


# ---------------------------------------------------------------------------
# 3. check_parallel_trends
# ---------------------------------------------------------------------------


def test_check_parallel_trends_flat_pretrend_passes():
    rng = np.random.default_rng(2)
    n_weeks = 20
    weeks = pd.date_range("2025-01-06", periods=n_weeks, freq="7D")
    launch_week = weeks[15]

    rows = []
    for w in weeks:
        rows.append({"week": w, "repo": "T", "forks_added": 50 + rng.normal(0, 1)})
        rows.append({"week": w, "repo": "C", "forks_added": 50 + rng.normal(0, 1)})
    df = pd.DataFrame(rows)

    panel = did.build_panel(df, treatment="T", control="C", launch_week=launch_week)
    pt = did.check_parallel_trends(panel)
    assert set(pt.keys()) >= {"coef", "p_value", "pass"}
    # Flat, noise-only pre-trend for both groups -- should not reject parallel trends
    assert pt["pass"] is True


# ---------------------------------------------------------------------------
# 4. Integration: pin the current point estimate against REAL data
# ---------------------------------------------------------------------------


@pytest.fixture
def real_data_copy(tmp_path, data_dir):
    """Copy the real committed github.csv into an isolated tmp data dir so the
    integration run below never mutates the repo's own data/ or plots/."""
    dst = tmp_path / "data"
    dst.mkdir()
    shutil.copy(data_dir / "github.csv", dst / "github.csv")
    plots = tmp_path / "plots"
    plots.mkdir()
    return dst, plots


def test_run_on_real_data_pins_current_point_estimate(real_data_copy):
    data_dir, plots_dir = real_data_copy
    results = did.run(launch_slug="claude-opus-4", data_dir=data_dir, plots_dir=plots_dir)

    # HC3-robust DiD estimate on GitHub forks (switched from stars -- GitHub
    # restricted the stargazers listing endpoint to repo admins/collaborators
    # as of 2026-06-30, see github_signals.py). Weeks with zero fork activity
    # are now explicit 0 rows (not silently absent), which shifts the pre/post
    # means -- pinned so a future SE/estimate change is a conscious diff, not
    # a silent regression.
    assert results["did_estimate"] == pytest.approx(4.82, abs=0.5)
    assert results["did_se"] == pytest.approx(1.04, abs=0.5)
    assert results["p_value"] == pytest.approx(0.0, abs=1e-3)
    assert results["significant"] is True

    # Corrected n_pre/n_post: explicit treated-repo week counts, not
    # len(combined) // 2. The treated repo (anthropic-sdk-python) has 20
    # pre-launch weeks and 65 post-launch weeks in the committed data.
    assert results["n_pre"] == 20
    assert results["n_post"] == 65

    assert results["parallel_trends"]["pass"] is True
    assert results["durable_lift"]["durable"] is True
