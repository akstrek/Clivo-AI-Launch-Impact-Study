"""
causal_impact.py
----------------
First-differenced OLS counterfactual on monthly Google Trends data. Supports
all 3 launch events via `run(launch_slug=...)` -- see config.CI_TREATED_BY_LAUNCH
for the treated/covariate assignment per launch (default launch_slug="gpt-5"):
  Treatment  : "ChatGPT" interest index  (GPT-5 launch -- 2025-08-07)
  Covariates : "Claude AI", "Gemini AI"  (same Trends batch)
  Pre-period : 2023-01-01 to 2025-07-01
  Post-period: 2025-08-01 to last available

FIX (v2): switched from level OLS to first-differenced OLS.
  Level OLS failed because Google Trends co-normalises all terms in a batch
  relative to the peak term. When ChatGPT surged post-GPT-5 it became the
  new 100-anchor, collapsing Claude AI to 1-6. The level model then produced
  wildly out-of-bounds counterfactuals (200-374 on a 0-100 scale).
  Differencing removes the level artefact: each delta is computed within the
  same normalisation window and is immune to cross-term rescaling.

Counterfactual = last_pre_level + cumsum(predicted_delta)
Effect         = actual_level - counterfactual_level

FIX (v3): the accumulated-error simulation (N_SIM=5000) previously only
re-drew *residual* noise around a FIXED point estimate of the regression
coefficients. With first-diff R^2 as low as ~0.04, almost all the true
uncertainty lives in the coefficients, not the residuals, so that band was
artificially tight -- confirmed by a placebo test (Claude AI as fake
"treated") finding a spurious significant effect under the old method.
Every simulation below now ALSO redraws the regression coefficients each
draw from their joint sampling distribution (`model.cov_params()`) via
`rng.multivariate_normal`, then recomputes predicted deltas against the
post-period design matrix before adding residual noise and accumulating via
cumsum. This propagates parameter uncertainty, not just residual noise, and
meaningfully widens both the main and placebo CIs.

v3 also adds:
  - `significant` is gated on BOTH pre-period model fit (R^2 >= 0.30) AND an
    expanded placebo battery passing (see below) AND sufficient post-period
    data (see v4 below) -- a "significant" effect from a model that can't
    explain its own pre-period, or that also "finds" a spurious effect on a
    fake-treated series, is not reported as real.
  - Placebo is now two tests, not one: "Claude AI ~ Gemini AI" (as before)
    AND its mirror "Gemini AI ~ Claude AI" (covariate and treated roles
    swapped). Both must pass for `placebo_pass`. This is not a real
    permutation test (only 3 terms exist in trends.csv -- see the
    `donor_pool_caveat` field below) but it is strictly more evidence than a
    single placebo direction. Generalized as a loop over `covariates` (always
    exactly 2, since trends.csv only ever has 3 terms total).
  - Covariate inclusion is gated on joint significance (the F-test of the two
    covariates in the pre-period fit). If the covariates don't jointly beat a
    no-covariate baseline (F p-value >= 0.05), the covariate-adjusted result
    is demoted to a secondary/reference figure inside `model_quality`, and
    the naive baseline-drift model (no covariates) becomes the PRIMARY
    headline result instead. See `primary_model` / `covariates_significant`
    in the results JSON.

Placebo: same first-diff procedure applied treating each covariate as the
fake "treated" series (against the other covariate), sharing one independent
RNG stream (seed 43) that is NOT the main analysis's stream (seed 42). The
naive baseline model (used when covariates fail the joint-significance gate)
gets its own RNG stream (seed 44) since it is new in v3 and was not part of
the original main/placebo seed contract.

Durable lift: effect at month 3 post-launch (approx week-12 analog), now
additionally required to fall outside the month-3 accumulated-error band.
Computed against whichever model is PRIMARY (see `primary_model`).

FIX (v4): CausalImpact's monthly cadence means a recently-launched event can
have too few post-period months for the first-diff OLS counterfactual to
mean anything (e.g. 1-2 months is not enough to estimate a stable mean
effect or CI). `MIN_POST_MONTHS` gates a new `insufficient_post_period_data`
flag, which in turn gates `significant` (both the covariate-adjusted and
naive-baseline `significant` computations) alongside r2_pass/placebo_pass.
This is a forward-looking guard: as of this writing all 3 launches have well
over `MIN_POST_MONTHS` post-period months, so it does not change today's
results, but it protects a future re-evaluation of a launch that just
happened.

DONOR-POOL LIMITATION (read this before trusting the covariate model):
The 2 covariates for any given launch are the other 2 terms in
config.CI_TREATED_BY_LAUNCH -- trends.csv only has these 3 terms total, and
Google Trends co-normalises all terms fetched in the same batch, so all
three are plausibly affected by the same AI-launch-driven attention cycle as
the treated series. There is currently no structurally-unrelated
(non-AI-chatbot) donor series in this dataset. The joint-significance gate +
naive-baseline fallback above is the mitigation in place given this
constraint; it is not a substitute for real independent controls.
"""

import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

import config

PLOTS_DIR = str(config.PLOTS_DIR)
os.makedirs(PLOTS_DIR, exist_ok=True)

DATA_DIR            = str(config.DATA_DIR)
PRE_START           = pd.Timestamp("2023-01-01")
N_SIM               = 5_000
R2_THRESHOLD        = 0.30
F_PVALUE_THRESHOLD  = 0.05
MIN_POST_MONTHS     = 3

# Defaults for fit_first_diff() when called standalone (e.g. tests) without an
# explicit treated/covariates pair -- match the gpt-5 launch (this module's
# default launch_slug).
TREATED    = config.CI_TREATED
COVARIATES = config.CI_COVARIATES


def _col(s):
    return s.replace(" ", "_")


def load_trends(data_dir) -> pd.DataFrame:
    """Load trends.csv, pivot to wide (week x term), filter to PRE_START onward."""
    tr   = pd.read_csv(os.path.join(data_dir, "trends.csv"), parse_dates=["week"])
    wide = tr.pivot(index="week", columns="term", values="interest").sort_index()
    wide.columns.name = None
    wide = wide[wide.index >= PRE_START]
    return wide


def fit_first_diff(d_pre_f, treated=TREATED, covariates=COVARIATES):
    """Fit OLS of `treated`'s first-differences on `covariates`' first-differences.

    The formula is built dynamically from `treated`/`covariates` (via `_col`)
    so this same function serves the main model, the naive baseline (called
    with `covariates=[]`), and both placebo directions -- no hardcoded
    formula strings.
    """
    formula = f"{_col(treated)} ~ {' + '.join(_col(c) for c in covariates) or '1'}"
    return smf.ols(formula, data=d_pre_f).fit()


def build_counterfactual(model, d_post_f, last_pre):
    """Accumulate predicted deltas from last_pre level to recover counterfactual
    levels. Covariate columns are read off the fitted model's own parameter
    names (`model.params.index`, minus "Intercept") rather than hardcoded, so
    this works for any treated/covariates combination the model was fit with.
    """
    covar_cols  = [c for c in model.params.index if c != "Intercept"]
    d_pred_res  = model.get_prediction(exog=d_post_f[covar_cols])
    d_pred_df   = d_pred_res.summary_frame(alpha=0.05)
    pred_deltas = d_pred_df["mean"].values
    counterfactual = last_pre + np.cumsum(pred_deltas)
    return counterfactual, pred_deltas


def simulate_effect_ci(model, exog_post_df, covar_names, last_pre, actual, rng, n_sim=N_SIM):
    """Accumulated-error Monte Carlo that propagates BOTH coefficient (parameter)
    uncertainty -- via `rng.multivariate_normal` over `model.cov_params()` -- AND
    residual noise, instead of residual noise alone around a fixed point estimate.

    Each of the `n_sim` draws: (1) samples a full coefficient vector from its
    joint sampling distribution, (2) recomputes predicted post-period deltas
    against `exog_post_df[covar_names]` using those sampled coefficients (plus
    the model's intercept), (3) adds iid residual noise on top, (4) accumulates
    via cumsum from `last_pre` the same way the point-estimate counterfactual is
    built. This is what makes the CI widen appropriately when the pre-period fit
    is weak (most of `model.cov_params()`'s mass sits in the coefficients, not
    residual variance) -- a fixed-coefficient residual-only simulation misses
    that entirely.

    `covar_names` must match `model.params.index` minus "Intercept" (order does
    not need to match `model.params.index` -- reordering happens below).
    """
    pred_res = model.get_prediction(exog=exog_post_df[covar_names])
    pred_deltas = pred_res.summary_frame(alpha=0.05)["mean"].values

    coef_names = list(model.params.index)  # e.g. ['Intercept', 'Claude_AI', 'Gemini_AI']
    X_post = exog_post_df[covar_names].copy()
    X_post.insert(0, "Intercept", 1.0)
    X_post = X_post[coef_names].values  # reorder columns to match model.params exactly

    resid_std  = float(np.sqrt(model.mse_resid))
    coef_draws = rng.multivariate_normal(model.params.values, model.cov_params().values, size=n_sim)
    pred_deltas_draws = coef_draws @ X_post.T          # (n_sim, T_post)
    sim_paths = last_pre + np.cumsum(
        pred_deltas_draws + rng.normal(0, resid_std, size=(n_sim, X_post.shape[0])),
        axis=1,
    )
    sim_effects      = actual[None, :] - sim_paths     # (n_sim, T_post)
    sim_mean_effects = sim_effects.mean(axis=1)
    ci_lo = float(np.percentile(sim_mean_effects, 2.5))
    ci_hi = float(np.percentile(sim_mean_effects, 97.5))
    effect_band_lo = np.percentile(sim_effects, 2.5, axis=0)
    effect_band_hi = np.percentile(sim_effects, 97.5, axis=0)
    return {
        "pred_deltas":     pred_deltas,
        "resid_std":       resid_std,
        "ci_lo":           ci_lo,
        "ci_hi":           ci_hi,
        "effect_band_lo":  effect_band_lo,
        "effect_band_hi":  effect_band_hi,
        "sim_paths":       sim_paths,
        "sim_effects":     sim_effects,
    }


def run(launch_slug: str = "gpt-5", data_dir=DATA_DIR, plots_dir=PLOTS_DIR,
        covariates: list[str] | None = None) -> dict:
    """`covariates`: optional override for the covariate list, defaulting to
    "every other launch's own treated term" (today's derivation from
    config.CI_TREATED_BY_LAUNCH) when not supplied. Exists for the admin
    onboarding pipeline, which may pass a caller-supplied covariate list
    (from events.json's `overrides.causal_impact.covariates` key) instead of
    the registry-derived default -- every existing call site (the __main__
    precompute loop, tests, api/main.py) omits it and gets today's behavior
    unchanged.
    """
    os.makedirs(plots_dir, exist_ok=True)

    treated             = config.CI_TREATED_BY_LAUNCH[launch_slug]
    default_covariates  = [v for k, v in config.CI_TREATED_BY_LAUNCH.items() if k != launch_slug]
    covariates          = covariates if covariates is not None else default_covariates
    launch_name  = config.LAUNCHES[launch_slug]["name"]
    launch_date  = pd.Timestamp(config.launch_date(launch_slug))
    launch_month = launch_date.replace(day=1)

    # -- Load & pivot ------------------------------------------------------------
    wide = load_trends(data_dir)

    pre  = wide[wide.index < launch_month]
    post = wide[wide.index >= launch_month]
    assert len(pre) > 0 and len(post) > 0, (
        "Empty pre- or post-period after filtering to PRE_START/launch_month -- "
        "check trends.csv date coverage."
    )

    # -- First differences ---------------------------------------------------------
    d_wide = wide.diff().dropna()          # monthly changes; first row becomes NaN
    d_pre  = d_wide[d_wide.index < launch_month]
    d_post = d_wide[d_wide.index >= launch_month]

    d_pre_f  = d_pre.rename(columns=_col)
    d_post_f = d_post.rename(columns=_col)

    # -- Fit OLS on pre-period changes ----------------------------------------------
    model = fit_first_diff(d_pre_f, treated=treated, covariates=covariates)

    # Accumulate from last pre-period observation to recover counterfactual levels
    # (point estimate -- unaffected by the CI-simulation change below).
    last_pre = float(pre[treated].iloc[-1])
    counterfactual, pred_deltas = build_counterfactual(model, d_post_f, last_pre)
    actual      = post[treated].values
    effect      = actual - counterfactual
    mean_effect = effect.mean()

    r2_pass = bool(model.rsquared >= R2_THRESHOLD)

    # -- Insufficient post-period data flag (fix v4) ---------------------------------
    # CausalImpact's monthly cadence means a launch that happened only 1-2 months
    # ago has too few post-period observations for the first-diff OLS
    # counterfactual (and its accumulated-error CI) to mean anything. Gates
    # `significant` below alongside r2_pass/placebo_pass.
    n_post_months = len(post)
    insufficient_post_period_data = bool(n_post_months < MIN_POST_MONTHS)

    # -- Covariate joint-significance gate (fix 4) -----------------------------------
    # F-test of the covariates jointly vs. an intercept-only baseline. If the
    # covariates don't jointly beat "no covariates", the covariate-adjusted
    # counterfactual should not be the headline result -- fall back to the naive
    # baseline-drift model instead. Moved up here (was previously computed near the
    # end) so the fallback can actually take effect below.
    covariates_significant = bool(model.f_pvalue < F_PVALUE_THRESHOLD)

    # -- Baseline-drift robustness check (no covariates) -----------------------------
    # Naive counterfactual: last pre-period level + cumsum(pre-period average
    # monthly treated-series delta). Fit as an intercept-only OLS (equivalent to
    # the sample mean) purely so it has a `.cov_params()` / `.mse_resid` to drive
    # its own accumulated-error CI below -- same treatment as the covariate model.
    naive_model           = fit_first_diff(d_pre_f, treated=treated, covariates=[])
    mean_pre_delta        = float(naive_model.params["Intercept"])
    counterfactual_naive  = last_pre + np.cumsum(np.full(len(post), mean_pre_delta))
    effect_naive          = actual - counterfactual_naive
    mean_effect_naive     = float(effect_naive.mean())

    naive_resid_std = float(np.sqrt(naive_model.mse_resid))
    naive_se_mean    = float(np.sqrt(naive_model.cov_params().iloc[0, 0]))
    # Own RNG stream (seed 44): this simulation is new in v3 (needed only when the
    # naive model becomes primary) and was not part of the original seed-42/seed-43
    # main/placebo contract, so it gets a fresh stream rather than borrowing theirs.
    naive_rng = np.random.default_rng(44)
    naive_coef_draws = naive_rng.normal(mean_pre_delta, naive_se_mean, size=N_SIM)
    naive_pred_deltas_draws = np.tile(naive_coef_draws[:, None], (1, len(post)))
    naive_sim_paths = last_pre + np.cumsum(
        naive_pred_deltas_draws + naive_rng.normal(0, naive_resid_std, size=(N_SIM, len(post))),
        axis=1,
    )
    naive_sim_effects      = actual[None, :] - naive_sim_paths
    naive_sim_mean_effects = naive_sim_effects.mean(axis=1)
    ci_lo_naive = float(np.percentile(naive_sim_mean_effects, 2.5))
    ci_hi_naive = float(np.percentile(naive_sim_mean_effects, 97.5))
    # The naive model has no covariates to contaminate and isn't covered by the
    # covariate model's placebo battery (which stress-tests the covariate-adjusted
    # procedure specifically) -- its significance is just its own CI test, plus the
    # same insufficient-post-period-data guard as the covariate model.
    naive_significant  = bool((not insufficient_post_period_data) and (ci_lo_naive > 0 or ci_hi_naive < 0))
    naive_band_lo = np.percentile(naive_sim_effects, 2.5, axis=0)
    naive_band_hi = np.percentile(naive_sim_effects, 97.5, axis=0)

    print()
    print(f"  Baseline drift (no covariates) mean effect : {mean_effect_naive:+.2f} index points "
          f"(95% CI [{ci_lo_naive:+.2f}, {ci_hi_naive:+.2f}])")

    # Accumulated-error simulation for the COVARIATE-ADJUSTED model: propagates
    # both coefficient uncertainty (model.cov_params()) and pre-period residual
    # std through the same cumsum used to build the counterfactual. Uses its own
    # RNG stream (seed 42) -- not shared with the placebo below -- so reordering
    # code elsewhere can't change either seed's draws.
    covariate_cols = [_col(c) for c in covariates]
    rng = np.random.default_rng(42)
    main_sim = simulate_effect_ci(model, d_post_f, covariate_cols, last_pre, actual, rng)
    resid_std       = main_sim["resid_std"]
    ci_lo_eff       = main_sim["ci_lo"]
    ci_hi_eff       = main_sim["ci_hi"]
    effect_band_lo  = main_sim["effect_band_lo"]
    effect_band_hi  = main_sim["effect_band_hi"]
    sim_paths       = main_sim["sim_paths"]

    # -- Placebo: loop over each covariate as fake "treated" (the other covariate
    # as its lone covariate), sharing one RNG stream (seed 43) ---------------------
    print()
    print("-- Placebo Tests (first-diff, independent RNG stream seed 43) -----------")

    placebo_rng = np.random.default_rng(43)
    placebo_results = []
    for i, placebo_treated in enumerate(covariates):
        # Always exactly 1 remaining element -- covariates always has exactly 2
        # entries (trends.csv only ever has 3 terms total: see
        # config.CI_TREATED_BY_LAUNCH).
        placebo_covariates = [c for c in covariates if c != placebo_treated]

        p_model    = fit_first_diff(d_pre_f, treated=placebo_treated, covariates=placebo_covariates)
        last_pre_p = float(pre[placebo_treated].iloc[-1])
        actual_p   = post[placebo_treated].values
        p_r2_pass  = bool(p_model.rsquared >= R2_THRESHOLD)

        p_covariate_cols = [_col(c) for c in placebo_covariates]
        p_sim = simulate_effect_ci(p_model, d_post_f, p_covariate_cols, last_pre_p, actual_p, placebo_rng)
        p_mean_effect = float((actual_p - build_counterfactual(p_model, d_post_f, last_pre_p)[0]).mean())
        p_ci = (p_sim["ci_lo"], p_sim["ci_hi"])
        # Gated on the placebo model's OWN r2_pass: a "significant" placebo effect
        # from a placebo model that can't explain its own pre-period is not strong
        # evidence of contamination either way, so don't let it fail the gate.
        p_sig  = bool(p_r2_pass and (p_ci[0] > 0 or p_ci[1] < 0))
        p_pass = not p_sig

        print(f"  [{i + 1}] {placebo_treated} ~ {' + '.join(placebo_covariates)} : "
              f"mean effect {p_mean_effect:+.2f}, "
              f"95% CI [{p_ci[0]:+.2f}, {p_ci[1]:+.2f}], R2={p_model.rsquared:.3f} "
              f"({'PASS' if p_pass else 'FAIL -- spurious effect'})")

        placebo_results.append({
            "series":      placebo_treated,
            "against":     ", ".join(placebo_covariates),
            "mean_effect": round(p_mean_effect, 2),
            "ci_95":       [round(p_ci[0], 2), round(p_ci[1], 2)],
            "r2_pass":     p_r2_pass,
            "significant": p_sig,
            "pass":        p_pass,
        })

    placebo_pass = bool(all(p["pass"] for p in placebo_results))
    print(f"  Overall placebo battery  : {'PASS' if placebo_pass else 'FAIL'}")

    # -- Significance gate (fix 1 + fix 3 + fix v4): require pre-period fit
    # quality AND the full placebo battery AND sufficient post-period data to
    # pass, not just "CI excludes 0". -----------------------------------------------
    significant = bool(
        r2_pass and placebo_pass and not insufficient_post_period_data
        and (ci_lo_eff > 0 or ci_hi_eff < 0)
    )

    # -- Primary model selection (fix 4) ---------------------------------------------
    primary_model = "covariate_adjusted" if covariates_significant else "naive_baseline"
    if primary_model == "covariate_adjusted":
        primary_counterfactual = counterfactual
        primary_pred_deltas    = pred_deltas
        primary_effect         = effect
        primary_mean_effect    = mean_effect
        primary_ci             = (ci_lo_eff, ci_hi_eff)
        primary_significant    = significant
        primary_band_lo        = effect_band_lo
        primary_band_hi        = effect_band_hi
    else:
        primary_counterfactual = counterfactual_naive
        primary_pred_deltas    = np.full(len(post), mean_pre_delta)
        primary_effect         = effect_naive
        primary_mean_effect    = mean_effect_naive
        primary_ci             = (ci_lo_naive, ci_hi_naive)
        primary_significant    = naive_significant
        primary_band_lo        = naive_band_lo
        primary_band_hi        = naive_band_hi

    # -- Month-3 durable lift (computed against the PRIMARY model) -------------------
    # "Durable" requires the month-3 effect to fall outside the month-3
    # accumulated-error band (not just agree in sign with the mean effect).
    # If `primary_significant` is False, `durable` is guaranteed False.
    durable         = None
    m3_effect       = None
    m3_outside_band = None
    if len(post) >= 3:
        m3_effect       = float(primary_effect[2])
        m3_outside_band = not (primary_band_lo[2] <= 0 <= primary_band_hi[2])
        durable = bool(primary_significant and m3_outside_band and (
            (primary_mean_effect > 0 and m3_effect > 0) or (primary_mean_effect < 0 and m3_effect < 0)
        ))

    # -- Print results --------------------------------------------------------------
    print()
    print("=" * 65)
    print("CausalImpact (First-Diff OLS)  --  Google Trends (monthly)")
    print("=" * 65)
    print(f"  Treatment  : {treated}  ({launch_name} launch {launch_date.date()})")
    print(f"  Covariates : {', '.join(covariates)}")
    print(f"  Pre-period : {pre.index.min().date()} to {pre.index.max().date()}  ({len(pre)} months)")
    print(f"  Post-period: {post.index.min().date()} to {post.index.max().date()}  ({len(post)} months)")
    print(f"  First-diff R2 (pre) : {model.rsquared:.3f}  (pass >= {R2_THRESHOLD:.2f}: {r2_pass})")
    print(f"  Covariates joint F-test p-value : {model.f_pvalue:.4f}  "
          f"(covariates_significant: {covariates_significant})")
    print(f"  Post-period months : {n_post_months}  "
          f"(insufficient_post_period_data: {insufficient_post_period_data}, min required: {MIN_POST_MONTHS})")
    print()
    print(f"  PRIMARY MODEL            : {primary_model}")
    print(f"  Last pre-period level    : {last_pre:.0f}")
    print(f"  Mean post-period effect  : {primary_mean_effect:+.2f} index points")
    print(f"  95% CI (accum. sim)      : [{primary_ci[0]:+.2f}, {primary_ci[1]:+.2f}]")
    print(f"  Significant              : {'YES' if primary_significant else 'NO'}")
    print(f"  Model quality (R2 >= {R2_THRESHOLD:.2f}) : {'PASS' if r2_pass else 'FAIL -- counterfactual is largely noise'}")
    if m3_effect is not None:
        print(f"  Month-3 effect           : {m3_effect:+.2f} index points")
        print(f"  Durable lift             : {'YES -- DURABLE' if durable else 'NO -- SPIKE-AND-FADE'}")
    if primary_model != "covariate_adjusted":
        print(f"  (Reference) Covariate-adjusted mean effect : {mean_effect:+.2f}, "
              f"95% CI [{ci_lo_eff:+.2f}, {ci_hi_eff:+.2f}], significant={significant}")

    print()
    print("  Month-by-month breakdown (primary model):")
    print(f"  {'Month':<12} {'Actual':>8} {'Counter':>8} {'Effect':>8} {'Pred-delta':>10}")
    for i, dt in enumerate(post.index):
        print(f"  {str(dt.date()):<12} {actual[i]:>8.1f} {primary_counterfactual[i]:>8.1f} "
              f"{primary_effect[i]:>+8.1f} {primary_pred_deltas[i]:>+10.1f}")

    # -- Plots ---------------------------------------------------------------------
    pre_actual = pre[treated].values
    pre_dates  = list(pre.index)
    post_dates = list(post.index)

    # Reuse the PRIMARY model's simulation paths for the plot band so the picture
    # and the reported CI agree (same simulation, same RNG stream).
    if primary_model == "covariate_adjusted":
        primary_sim_paths = sim_paths
    else:
        primary_sim_paths = naive_sim_paths
    cf_band_lo = np.percentile(primary_sim_paths, 2.5,  axis=0)
    cf_band_hi = np.percentile(primary_sim_paths, 97.5, axis=0)

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 8), sharex=False)
    fig.suptitle(
        f"CausalImpact (First-Diff) -- {treated} Trends: {launch_name} Launch ({launch_date.date()})  "
        f"[primary: {primary_model}]",
        fontsize=13, fontweight="bold"
    )

    # Panel 1: actual vs counterfactual
    ax1.plot(pre_dates,  pre_actual,     color="#2563eb", lw=2, label=f"Actual ({treated})")
    ax1.plot(post_dates, actual,          color="#2563eb", lw=2)
    ax1.plot(post_dates, primary_counterfactual,  color="#f97316", lw=1.8, ls="--",
             label=f"Counterfactual ({primary_model})")
    ax1.fill_between(post_dates, cf_band_lo, cf_band_hi,
                     alpha=0.15, color="#f97316", label="95% counterfactual band")
    ax1.axvline(launch_month, color="#dc2626", lw=1.5, ls=":",
                label=f"Launch ({launch_date.date()})")
    ax1.axvspan(pre.index.min(), launch_month, alpha=0.04, color="gray")
    ax1.set_ylabel("Interest index (0-100)")
    ax1.set_title("Actual vs Counterfactual -- Google Trends")
    ax1.legend(fontsize=9)
    ax1.grid(axis="y", lw=0.4, alpha=0.5)

    # Panel 2: monthly effects
    ax2.bar(post_dates, primary_effect,
            color=["#16a34a" if e > 0 else "#dc2626" for e in primary_effect],
            alpha=0.75, label="Monthly effect")
    ax2.axhline(primary_mean_effect, color="#2563eb", lw=1.5, ls="--",
                label=f"Mean effect ({primary_mean_effect:+.1f})")
    ax2.axhspan(primary_ci[0], primary_ci[1], alpha=0.15, color="#2563eb",
                label=f"95% CI [{primary_ci[0]:+.1f}, {primary_ci[1]:+.1f}]")
    ax2.axhline(0, color="black", lw=0.8)
    if m3_effect is not None:
        ax2.scatter([post_dates[2]], [m3_effect], color="#7c3aed", zorder=5, s=80,
                    label=f"Month-3 effect ({m3_effect:+.1f})")
    ax2.set_ylabel("Effect (actual - counterfactual)")
    ax2.set_title(
        f"Post-period Effect  |  Mean: {primary_mean_effect:+.1f}  Significant: {'YES' if primary_significant else 'NO'}"
    )
    ax2.legend(fontsize=9)
    ax2.grid(axis="y", lw=0.4, alpha=0.5)

    fig.autofmt_xdate(rotation=25)
    plt.tight_layout()
    plot_path = os.path.join(plots_dir, f"causal_impact_{launch_slug}.png")
    fig.savefig(plot_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"Plot saved    to {plot_path}")

    # -- Save -----------------------------------------------------------------------
    results = {
        "method":           "CausalImpact_FirstDiff_OLS",
        "treated_series":   treated,
        "covariates":       covariates,
        "launch_date":      str(launch_date.date()),
        "pre_start":        str(PRE_START.date()),
        "n_pre_months":     len(pre),
        "n_post_months":    n_post_months,
        "insufficient_post_period_data": insufficient_post_period_data,
        "first_diff_r2":    round(float(model.rsquared), 4),
        "last_pre_level":   round(last_pre, 1),
        "primary_model":            primary_model,
        "covariates_significant":   covariates_significant,
        "mean_effect":      round(primary_mean_effect, 2),
        "ci_95":            [round(primary_ci[0], 2), round(primary_ci[1], 2)],
        "significant":      bool(primary_significant),
        "month3_effect":    round(m3_effect, 2) if m3_effect is not None else None,
        "durable":          bool(durable) if durable is not None else None,
        "model_quality": {
            "first_diff_r2":          round(float(model.rsquared), 4),
            "r2_pass":                r2_pass,
            "resid_std":              round(resid_std, 2),
            "covariates_f_pvalue":    round(float(model.f_pvalue), 4),
            "covariates_significant": covariates_significant,
            # Secondary/reference figures: the covariate-adjusted model's own
            # numbers, demoted here (rather than reported as the headline) when
            # `primary_model == "naive_baseline"`. Always populated so the
            # covariate-adjusted result stays inspectable either way.
            "covariate_adjusted": {
                "mean_effect": round(mean_effect, 2),
                "ci_95":       [round(ci_lo_eff, 2), round(ci_hi_eff, 2)],
                "significant": significant,
                "r2_pass":     r2_pass,
            },
            "caveat": (
                "Covariates are Google Trends terms co-normalized with the treated series; "
                "post-launch covariate values are partially contaminated by the treatment. "
                "Counterfactual uncertainty accumulates over the post-period."
            ),
            "donor_pool_caveat": (
                f"{covariates[0]} and {covariates[1]} are NOT independent controls: trends.csv "
                "contains only these 3 terms (see config.CI_TREATED_BY_LAUNCH), fetched in the "
                f"same Google Trends batch as the treated {treated} series, so all three are "
                "plausibly affected by the same AI-launch attention cycle rather than being "
                "structurally unrelated donors. The covariate joint-significance gate and "
                "naive-baseline fallback (see `primary_model`) are the mitigation currently in "
                "place given this data constraint -- they are not a substitute for real "
                "independent controls."
            ),
        },
        "baseline_drift": {
            "mean_effect": round(mean_effect_naive, 2),
            "ci_95":       [round(ci_lo_naive, 2), round(ci_hi_naive, 2)],
            "significant": naive_significant,
            "note": "Counterfactual from pre-period average monthly change, no covariates.",
        },
        "monthly": [
            {
                "month":           str(post.index[i].date()),
                "actual":          round(float(actual[i]), 1),
                "counterfactual":  round(float(primary_counterfactual[i]), 1),
                "effect":          round(float(primary_effect[i]), 1),
                "predicted_delta": round(float(primary_pred_deltas[i]), 1),
                "band_lo":         round(float(primary_band_lo[i]), 1),
                "band_hi":         round(float(primary_band_hi[i]), 1),
            }
            for i in range(len(post))
        ],
        "placebo_tests": placebo_results,
        "placebo_pass": placebo_pass,
    }

    out = os.path.join(data_dir, f"causal_impact_results_{launch_slug}.json")
    with open(out, "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nResults saved to {out}")

    return results


if __name__ == "__main__":
    for slug in config.LAUNCHES:
        run(launch_slug=slug)
