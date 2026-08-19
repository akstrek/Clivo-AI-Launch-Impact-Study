"""
did.py
------
Difference-in-Differences, parameterized over `config.LAUNCHES` (multi-event
switcher, Phase 1). `run(launch_slug=...)` resolves per launch:
  Treatment : config.EVENT_REPOS[launch_slug]   (e.g. anthropics/anthropic-sdk-python
              for "claude-opus-4" -- 2025-05-22)
  Control   : config.DID_CONTROL_REPO -- mistralai/client-python, fixed across
              all 3 launches (no event of its own in any of the 3 windows)
  Outcome   : weekly forks_added (switched from stars_added -- GitHub
              restricted the stargazers listing endpoint to repo
              admins/collaborators as of 2026-06-30, see github_signals.py)
  Window    : all available pre-period + full available post-period
  SE        : HC3 heteroskedasticity-robust
  Validity  : parallel trends test (pre-period time x treated interaction)
  Durable   : week-12 gap vs pre-period baseline (one-sample t-test)

Outputs are written per launch as data/did_results_{launch_slug}.json and
plots/did_{launch_slug}.png. For the default launch ("claude-opus-4") the
bare data/did_results.json and plots/did.png are ALSO written, since
tests/test_results_schema.py reads those bare filenames directly.
"""

import json
import os
import shutil

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats

import config

PLOTS_DIR = str(config.PLOTS_DIR)
DATA_DIR = str(config.DATA_DIR)

LAUNCH_DATE = pd.Timestamp(config.launch_date("claude-opus-4"))
# Align to Monday of the launch week
LAUNCH_WEEK = LAUNCH_DATE - pd.Timedelta(days=LAUNCH_DATE.dayofweek)
POST_WEEKS  = 12
TREATMENT   = config.DID_TREATED_REPO
CONTROL     = config.DID_CONTROL_REPO


# ---------------------------------------------------------------------------
# Load & window
# ---------------------------------------------------------------------------


def load_github(data_dir) -> pd.DataFrame:
    """Load github.csv (all repos, unfiltered)."""
    return pd.read_csv(os.path.join(data_dir, "github.csv"), parse_dates=["week"])


def build_panel(df: pd.DataFrame, treatment: str = TREATMENT, control: str = CONTROL,
                 launch_week: pd.Timestamp = LAUNCH_WEEK) -> pd.DataFrame:
    """Filter to treatment/control repos and add the DiD dummy columns
    (treated, post, treated_post) plus a week index `t` from the earliest
    common date."""
    panel = df[df["repo"].isin([treatment, control])].copy()

    panel["treated"]      = (panel["repo"] == treatment).astype(int)
    panel["post"]         = (panel["week"] >= launch_week).astype(int)
    panel["treated_post"] = panel["treated"] * panel["post"]
    # Week index from the earliest common date
    t0 = panel["week"].min()
    panel["t"] = ((panel["week"] - t0) / pd.Timedelta("7D")).round().astype(int)
    return panel


def count_pre_post_weeks(panel: pd.DataFrame, treatment: str = TREATMENT) -> tuple[int, int]:
    """Count pre/post weeks for the TREATED repo only.

    The original implementation used `len(pre) // 2` / `len(post) // 2` on the
    combined (treatment + control) rows, which silently assumed both repos
    contributed an equal number of weekly rows. When the panel is unbalanced
    (e.g. one repo's data collection starts/ends a week off from the other's),
    that formula rounds down to the SMALLER repo's count instead of reporting
    the treated repo's own week coverage. Counting the treated repo's rows
    directly is correct regardless of how many weeks the control repo has.
    """
    treated_rows = panel[panel["repo"] == treatment]
    n_pre  = int((treated_rows["post"] == 0).sum())
    n_post = int((treated_rows["post"] == 1).sum())
    return n_pre, n_post


# ---------------------------------------------------------------------------
# DiD regression
# ---------------------------------------------------------------------------


def fit_did(panel: pd.DataFrame) -> dict:
    """Pooled OLS with HC3 heteroskedasticity-robust SEs. Returns raw
    (unrounded) estimate/SE/CI/p-value -- rounding happens at JSON-serialize
    time in `run()`."""
    model = smf.ols(
        "forks_added ~ treated + post + treated_post", data=panel
    ).fit(cov_type="HC3")

    delta = model.params["treated_post"]
    se    = model.bse["treated_post"]
    pval  = model.pvalues["treated_post"]
    ci_lo, ci_hi = model.conf_int().loc["treated_post"]

    return {
        "model": model,
        "delta": delta,
        "se":    se,
        "pval":  pval,
        "ci_lo": ci_lo,
        "ci_hi": ci_hi,
    }


def check_parallel_trends(panel: pd.DataFrame) -> dict:
    """Pre-period time x treated interaction test. p >= 0.10 is treated as a
    pass (no evidence pre-trends diverge)."""
    pre = panel[panel["post"] == 0]
    pt  = smf.ols("forks_added ~ t * treated", data=pre).fit()
    # statsmodels renders the interaction as "t:treated"
    pt_key = next(
        (k for k in pt.params.index if ":" in k and "t" in k and "treated" in k),
        None
    )
    pt_coef = float(pt.params[pt_key])  if pt_key else float("nan")
    pt_pval = float(pt.pvalues[pt_key]) if pt_key else float("nan")
    pt_pass = (not np.isnan(pt_pval)) and pt_pval >= 0.10

    return {"coef": pt_coef, "p_value": pt_pval, "pass": pt_pass}


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------


def run(launch_slug: str = "claude-opus-4", data_dir=DATA_DIR, plots_dir=PLOTS_DIR,
        control: str | None = None) -> dict:
    """`control`: optional override for the control repo, defaulting to
    `config.DID_CONTROL_REPO` when not supplied. Exists for the admin
    onboarding pipeline, which may pass a caller-supplied control repo (from
    events.json's `overrides.did.control` key) instead of the registry
    default -- every existing call site (the __main__ precompute loop,
    tests, api/main.py) omits it and gets today's behavior unchanged.
    """
    os.makedirs(plots_dir, exist_ok=True)

    launch_name = config.LAUNCHES[launch_slug]["name"]
    launch_date = pd.Timestamp(config.LAUNCHES[launch_slug]["date"])
    # Align to Monday of the launch week
    launch_week = launch_date - pd.Timedelta(days=launch_date.dayofweek)
    treatment = config.EVENT_REPOS[launch_slug]
    control   = control if control is not None else config.DID_CONTROL_REPO

    gh = load_github(data_dir)
    panel = build_panel(gh, treatment=treatment, control=control, launch_week=launch_week)

    pre  = panel[panel["post"] == 0]
    post = panel[panel["post"] == 1]

    # -- DiD regression -------------------------------------------------------------
    fit   = fit_did(panel)
    delta = fit["delta"]
    se    = fit["se"]
    pval  = fit["pval"]
    ci_lo, ci_hi = fit["ci_lo"], fit["ci_hi"]

    print("=" * 65)
    print("Difference-in-Differences  --  GitHub Forks")
    print("=" * 65)
    print(f"  Treatment : {treatment}")
    print(f"  Control   : {control}")
    print(f"  Launch    : {launch_name} -- {launch_date.date()}  (week of {launch_week.date()})")
    print(f"  Pre obs   : {len(pre)} rows ({pre['week'].min().date()} to {pre['week'].max().date()})")
    print(f"  Post obs  : {len(post)} rows ({post['week'].min().date()} to {post['week'].max().date()})")
    print()
    print(f"  DiD estimate : {delta:+.1f} forks/week")
    print(f"  Std error    : {se:.2f}  (HC3 robust)")
    print(f"  95% CI       : [{ci_lo:+.1f}, {ci_hi:+.1f}]")
    sig = pval < 0.05
    print(f"  p-value      : {pval:.4f}  ({'significant' if sig else 'not significant'} at alpha=0.05)")

    # -- Parallel trends (pre-period time x treated interaction) --------------------
    pt = check_parallel_trends(panel)
    pt_coef, pt_pval, pt_pass = pt["coef"], pt["p_value"], pt["pass"]

    print()
    print("-- Parallel Trends Test (pre-period) --------------------------")
    print(f"  Time x Treated coef : {pt_coef:+.4f}")
    print(f"  p-value             : {pt_pval:.4f}  "
          f"({'PASS -- trends parallel (p>=0.10)' if pt_pass else 'WARN -- trends may diverge (p<0.10)'})")

    # -- n_pre / n_post: explicit treated-repo week counts --------------------------
    n_pre, n_post = count_pre_post_weeks(panel, treatment)

    # -- Durable lift: week-12 gap vs pre-period baseline --------------------------
    pivot = (
        panel.pivot_table(index="week", columns="repo", values="forks_added")
             .rename(columns={treatment: "treat", control: "ctrl"})
    )
    pivot["gap"] = pivot["treat"] - pivot["ctrl"]

    pre_gap  = pivot.loc[pivot.index < launch_week, "gap"].dropna()
    post_gap = pivot.loc[pivot.index >= launch_week, "gap"].dropna()

    # Week-12 = the 12th post-launch week (index 11 if 0-based)
    w12_date = launch_week + pd.Timedelta(weeks=11)
    w12_gap  = float(pivot.loc[w12_date, "gap"]) if w12_date in pivot.index else float("nan")

    if not np.isnan(w12_gap):
        t_stat, t_pval_w12 = stats.ttest_1samp(pre_gap, popmean=w12_gap)
        durable = t_pval_w12 < 0.05
    else:
        t_stat = t_pval_w12 = float("nan")
        durable = False

    print()
    print("-- Durable Lift (week 12 post-launch) -------------------------")
    print(f"  Pre-period mean gap  : {pre_gap.mean():+.1f} forks/week")
    print(f"  Post-period mean gap : {post_gap.mean():+.1f} forks/week")
    if not np.isnan(w12_gap):
        print(f"  Week-12 gap          : {w12_gap:+.1f} forks/week")
        print(f"  t-stat (vs pre mean) : {t_stat:+.3f}  p={t_pval_w12:.4f}")
        print(f"  Classification       : {'DURABLE' if durable else 'SPIKE-AND-FADE'}")
    else:
        print("  Week-12 data not yet available in dataset.")

    # -- Plots ---------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 8), sharex=False)
    fig.suptitle(f"DiD -- GitHub Forks: {launch_name} Launch ({launch_date.date()})", fontsize=13, fontweight="bold")

    # Panel 1: raw series
    treat_series = panel[panel["repo"] == treatment].set_index("week")["forks_added"]
    ctrl_series  = panel[panel["repo"] == control].set_index("week")["forks_added"]

    ax1.plot(treat_series.index, treat_series.values, color="#2563eb", lw=2,
             label=f"Treatment ({treatment})")
    ax1.plot(ctrl_series.index, ctrl_series.values, color="#f97316", lw=2, ls="--",
             label=f"Control ({control})")
    ax1.axvline(launch_week, color="#dc2626", lw=1.5, ls=":", label=f"Launch week ({launch_week.date()})")
    ax1.axvspan(panel["week"].min(), launch_week, alpha=0.04, color="gray")
    ax1.set_ylabel("Forks added / week")
    ax1.set_title("Weekly Forks -- Treatment vs Control")
    ax1.legend(fontsize=9)
    ax1.yaxis.set_major_locator(mticker.MaxNLocator(integer=True))
    ax1.grid(axis="y", lw=0.4, alpha=0.5)

    # Panel 2: gap series + DiD annotation
    ax2.plot(pivot.index, pivot["gap"].values, color="#7c3aed", lw=2, label="Gap (treat - ctrl)")
    ax2.axhline(float(pre_gap.mean()), color="gray", lw=1, ls="--", label=f"Pre-period mean gap ({pre_gap.mean():+.1f})")
    ax2.axvline(launch_week, color="#dc2626", lw=1.5, ls=":", label=f"Launch week")
    if not np.isnan(w12_gap):
        ax2.scatter([w12_date], [w12_gap], color="#16a34a", zorder=5,
                    label=f"Week-12 gap ({w12_gap:+.1f})", s=70)
    # DiD estimate band
    ax2.axhspan(float(pre_gap.mean()) + ci_lo, float(pre_gap.mean()) + ci_hi,
                alpha=0.12, color="#2563eb", label=f"DiD 95% CI [{ci_lo:+.1f}, {ci_hi:+.1f}]")
    ax2.axhspan(float(pre_gap.mean()), float(pre_gap.mean()) + delta,
                alpha=0.20, color="#16a34a")
    ax2.axhline(0, color="black", lw=0.6)
    ax2.set_ylabel("Forks/week (treat - ctrl)")
    ax2.set_title(f"Gap Series  |  DiD estimate: {delta:+.1f} forks/week  (p={pval:.4f})")
    ax2.legend(fontsize=9)
    ax2.grid(axis="y", lw=0.4, alpha=0.5)

    fig.autofmt_xdate(rotation=25)
    plt.tight_layout()
    plot_path = os.path.join(plots_dir, f"did_{launch_slug}.png")
    fig.savefig(plot_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"Plot saved    to {plot_path}")

    if launch_slug == "claude-opus-4":
        # Bare filename kept for backward compatibility: tests/test_results_schema.py
        # reads plots/did.png directly (not a per-launch name), and that test file
        # is out of scope for this refactor.
        bare_plot_path = os.path.join(plots_dir, "did.png")
        shutil.copyfile(plot_path, bare_plot_path)
        print(f"Plot also saved to {bare_plot_path} (default-launch bare filename)")

    # -- Save results ---------------------------------------------------------------
    results = {
        "method":     "DiD",
        "treatment":  treatment,
        "control":    control,
        "launch_date": str(launch_date.date()),
        "launch_week": str(launch_week.date()),
        "n_pre":       n_pre,
        "n_post":      n_post,
        "did_estimate": round(delta, 2),
        "did_se":       round(se, 2),
        "ci_95":        [round(ci_lo, 2), round(ci_hi, 2)],
        "p_value":      round(pval, 4),
        "significant":  bool(sig),
        "parallel_trends": {
            "coef":   round(pt_coef, 4),
            "p_value": round(pt_pval, 4),
            "pass":   bool(pt_pass),
        },
        "durable_lift": {
            "pre_mean_gap":  round(float(pre_gap.mean()), 2),
            "post_mean_gap": round(float(post_gap.mean()), 2),
            "week12_gap":    round(w12_gap, 2) if not np.isnan(w12_gap) else None,
            "t_pval":        round(t_pval_w12, 4) if not np.isnan(t_pval_w12) else None,
            "durable":       bool(durable),
        },
    }

    out = os.path.join(data_dir, f"did_results_{launch_slug}.json")
    with open(out, "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nResults saved to {out}")

    if launch_slug == "claude-opus-4":
        # Bare filename kept for backward compatibility: tests/test_results_schema.py
        # reads data/did_results.json directly (not a per-launch name), and that
        # test file is out of scope for this refactor.
        bare_out = os.path.join(data_dir, "did_results.json")
        with open(bare_out, "w") as f:
            json.dump(results, f, indent=2)
        print(f"Results also saved to {bare_out} (default-launch bare filename)")

    return results


if __name__ == "__main__":
    for slug in config.LAUNCHES:
        run(launch_slug=slug)
