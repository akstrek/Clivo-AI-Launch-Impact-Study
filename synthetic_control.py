"""
synthetic_control.py
--------------------
Synthetic Control, generalised to run for any of the 3 launches in
config.LAUNCHES (claude-opus-4, gpt-5, gemini-3-pro). `run(launch_slug,
treated, donors, out_suffix)` is parameterised -- nothing here is hardcoded
to a single launch any more. Calling `run()` with no args reproduces today's
committed default exactly (treated="Gemini", donors=config.SC_DONOR_POOLS
["gemini-3-pro"], unsuffixed output filenames) for backward compatibility
with api/main.py and the frontend, which read synthetic_control_results.json
/ synthetic_control.png with no suffix.

For a given launch:
  Treated    : the launch's HN term post count (see config.SC_TREATED_BY_LAUNCH)
  Donors     : config.SC_DONOR_POOLS[launch_slug], hand-curated from the
               contamination audit below
  Pre-period : 2025-01-06 to week before launch
  Post-period: launch week onward (all available data)

Two variants are fit and reported side by side:
  - "level"    : classic SCM on raw levels (w >= 0, sum(w) = 1).
  - "demeaned" : same convex-weight optimisation on each unit's own
                 pre-period-demeaned series, plus an intercept so the
                 reconstructed level series is comparable to "level".
                 This addresses the textbook "treated unit outside the
                 convex hull of donors" failure: a treated term's pre-period
                 HN post level can sit above every donor's, so a plain convex
                 combination of levels can never reach it and the optimizer
                 collapses onto the single highest-level donor while still
                 underfitting badly. Demeaning matches *trajectories* instead
                 of *levels*, which does not have this ceiling.

Validity:
  - Pre-period MSPE relative to treated mean (< 5% target)
  - Permutation inference: rank treated post-period gap vs all donor placebos
    Note: with 4 donors + 1 treated = 5 units, min achievable p = 1/5 = 0.20
  - `audit_donor_contamination()` generalises the original "Claude excluded
    because its HN posts exploded" judgment call into a checkable diagnostic:
    a candidate donor is flagged if ITS OWN post-launch mean deviates sharply
    (z-score-style, > ~2 pre-launch std) from its own pre-launch mean. See the
    audit run under `if __name__ == "__main__"` and config.SC_DONOR_POOLS for
    the resulting per-launch donor pools.

Verdict: "durable" requires ALL of (a) pre-period fit passes the MSPE gate,
(b) treated is top-ranked in the permutation test, and (c) the week-12 gap
is still positive. Failing the fit gate can never be reported as "durable" --
at best it is "suggestive" (top-ranked, positive gap, but the counterfactual
itself is not trustworthy).
"""

import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.optimize import Bounds, minimize

import config
from donor_audit import audit_donor_contamination

PLOTS_DIR = str(config.PLOTS_DIR)
os.makedirs(PLOTS_DIR, exist_ok=True)

DATA_DIR    = str(config.DATA_DIR)
MSPE_TARGET = 0.05


def _synth_weights(Z_treated: np.ndarray, Z_donors: np.ndarray) -> np.ndarray:
    """Find w (sum=1, w>=0) minimising ||Z_treated - Z_donors @ w||2.

    The objective is a convex quadratic (sum of squares) over a convex simplex
    constraint set, so any converged local optimum is the global optimum --
    *if* SLSQP actually converges properly. In practice, a single starting
    point at the uniform weight vector can land SLSQP on a false "success" at
    a point that is nowhere near the minimum (observed on the demeaned donor
    matrix here, where the donor columns differ by orders of magnitude in
    scale and the uniform start's linearized subproblem stalls at itself).
    Multi-start from the uniform vector plus each simplex vertex and keeping
    the best converged result makes this robust without changing the
    well-behaved (level) case, which already lands on the same corner
    solution from any start.
    """
    J = Z_donors.shape[1]
    starts = [np.ones(J) / J] + list(np.eye(J))

    best_w, best_obj = None, np.inf
    for x0 in starts:
        res = minimize(
            fun=lambda w: np.sum((Z_treated - Z_donors @ w) ** 2),
            x0=x0,
            method="SLSQP",
            bounds=Bounds(lb=0.0, ub=1.0),
            constraints=[{"type": "eq", "fun": lambda w: w.sum() - 1}],
            options={"ftol": 1e-12, "maxiter": 2000},
        )
        if res.success and res.fun < best_obj:
            best_w, best_obj = res.x, res.fun

    if best_w is None:
        raise RuntimeError("SLSQP failed to converge from any starting point")

    w = best_w
    # SLSQP's equality constraint is enforced to `ftol`, not exactly -- weights
    # routinely come back as e.g. 0.9999997. The JSON rounds to 4dp which
    # absorbs that. Only renormalize if the solver actually drifted meaningfully
    # (would indicate a real optimizer failure, not float noise).
    total = w.sum()
    if abs(total - 1.0) > 1e-3:
        w = w / total
    return w


def _fit_level(Z_treated: np.ndarray, Z_donors: np.ndarray, Y_treated: np.ndarray,
               Y_donors: np.ndarray) -> dict:
    """Classic SCM fit on raw levels."""
    w_opt = _synth_weights(Z_treated, Z_donors)

    synth_pre = Z_donors @ w_opt
    mspe      = float(np.mean((Z_treated - synth_pre) ** 2))
    rmse      = float(np.sqrt(mspe))
    mean_pre  = float(Z_treated.mean())
    rel_mspe  = mspe / (mean_pre ** 2) if mean_pre > 0 else float("nan")

    synth_post = Y_donors @ w_opt
    gap        = Y_treated - synth_post
    mean_gap   = float(gap.mean())
    w12_gap    = float(gap[11]) if len(gap) >= 12 else None

    return {
        "weights":    w_opt,
        "synth_pre":  synth_pre,
        "synth_post": synth_post,
        "gap":        gap,
        "mspe":       mspe,
        "rmse":       rmse,
        "rel_mspe":   rel_mspe,
        "mean_gap":   mean_gap,
        "w12_gap":    w12_gap,
        "intercept":  0.0,
    }


def _fit_demeaned(Z_treated: np.ndarray, Z_donors: np.ndarray, Y_treated: np.ndarray,
                   Y_donors: np.ndarray) -> dict:
    """SCM fit on pre-period-demeaned series, reconstructed back to levels via
    an intercept (treated pre-mean minus the weighted donor pre-means)."""
    treated_pre_mean = Z_treated.mean()
    donor_pre_means  = Z_donors.mean(axis=0)

    Z_t_dm = Z_treated - treated_pre_mean
    Z_d_dm = Z_donors - donor_pre_means

    w_dm = _synth_weights(Z_t_dm, Z_d_dm)
    intercept = treated_pre_mean - donor_pre_means @ w_dm

    synth_pre  = Z_donors @ w_dm + intercept
    mspe       = float(np.mean((Z_treated - synth_pre) ** 2))
    rmse       = float(np.sqrt(mspe))
    rel_mspe   = mspe / (treated_pre_mean ** 2) if treated_pre_mean > 0 else float("nan")

    synth_post = Y_donors @ w_dm + intercept
    gap        = Y_treated - synth_post
    mean_gap   = float(gap.mean())
    w12_gap    = float(gap[11]) if len(gap) >= 12 else None

    return {
        "weights":    w_dm,
        "synth_pre":  synth_pre,
        "synth_post": synth_post,
        "gap":        gap,
        "mspe":       mspe,
        "rmse":       rmse,
        "rel_mspe":   rel_mspe,
        "mean_gap":   mean_gap,
        "w12_gap":    w12_gap,
        "intercept":  float(intercept),
    }


FITTERS = {"level": _fit_level, "demeaned": _fit_demeaned}


def _permutation_test(pre: pd.DataFrame, post: pd.DataFrame, mean_gap: float,
                       fit_fn, treated: str, donors: list[str]) -> dict:
    """Placebo-in-space permutation test: treat each donor as if it were the
    treated unit (donor pool = the other donors + the real treated unit), using
    the SAME fitter (level or demeaned) as the treated fit so the ranking is
    apples-to-apples."""
    placebo_gaps = {}
    for donor in donors:
        pool    = [treated] + [d for d in donors if d != donor]
        Zp      = pre[donor].values
        Dp_pre  = pre[pool].values
        Yp_act  = post[donor].values
        Dp_post = post[pool].values
        fit_p   = fit_fn(Zp, Dp_pre, Yp_act, Dp_post)
        placebo_gaps[donor] = fit_p["mean_gap"]

    all_mean_gaps = [mean_gap] + list(placebo_gaps.values())
    rank          = sum(g >= mean_gap for g in all_mean_gaps)   # 1 = largest
    p_perm        = rank / len(all_mean_gaps)
    min_p         = 1 / len(all_mean_gaps)
    top_ranked    = rank == 1

    return {
        "placebo_gaps":  placebo_gaps,
        "all_mean_gaps": all_mean_gaps,
        "rank":          rank,
        "p_perm":        p_perm,
        "min_p":         min_p,
        "top_ranked":    top_ranked,
    }


def _placebo_full_gap_paths(pre: pd.DataFrame, post: pd.DataFrame, fit_fn,
                             treated: str, donors: list[str]) -> dict:
    """Full pre+post gap path per donor placebo, for the gap-path plot panel."""
    paths = {}
    for donor in donors:
        pool    = [treated] + [d for d in donors if d != donor]
        Zp      = pre[donor].values
        Dp_pre  = pre[pool].values
        Yp_act  = post[donor].values
        Dp_post = post[pool].values
        fit_p   = fit_fn(Zp, Dp_pre, Yp_act, Dp_post)
        pre_gap_p  = Zp - fit_p["synth_pre"]
        post_gap_p = Yp_act - fit_p["synth_post"]
        paths[donor] = list(pre_gap_p) + list(post_gap_p)
    return paths


# audit_donor_contamination is now defined in donor_audit.py (imported above)
# so config.py's registry-driven auto-selection (event_selection.py) can
# reuse the exact same implementation without pulling in this module's
# matplotlib/scipy.optimize dependencies or risking a circular import
# (this module imports config, so config can't safely import this module
# back -- see donor_audit.py's docstring).


def run(launch_slug: str = "gemini-3-pro",
        data_dir=DATA_DIR,
        plots_dir=PLOTS_DIR,
        treated: str | None = None,
        donors: list[str] | None = None,
        out_suffix: str = "") -> dict:
    os.makedirs(plots_dir, exist_ok=True)

    treated = treated or config.SC_TREATED_BY_LAUNCH[launch_slug]
    donors  = donors  or config.SC_DONOR_POOLS[launch_slug]

    launch_info  = config.LAUNCHES[launch_slug]
    launch_name  = launch_info["name"]
    LAUNCH_DATE  = pd.Timestamp(launch_info["date"])
    # LAUNCH_WEEK is derived locally (Monday of launch week) -- config stores
    # only the raw launch date, not the week-aligned value.
    LAUNCH_WEEK  = LAUNCH_DATE - pd.Timedelta(days=LAUNCH_DATE.dayofweek)

    # -- Load & pivot ---------------------------------------------------------------
    hn   = pd.read_csv(os.path.join(data_dir, "hn.csv"), parse_dates=["week"])
    wide = hn.pivot(index="week", columns="term", values="post_count").sort_index()
    wide.columns.name = None

    # hn_signals.py writes a -1 sentinel row when a fetch fails. A bad refresh
    # must not silently enter the SLSQP fit as a real observation.
    assert (wide >= 0).all().all(), "negative post_count -- failed fetch sentinel in hn.csv"
    # The pivot can also produce NaN if any term is missing a week; SLSQP would
    # silently propagate that NaN into garbage weights.
    assert not wide[[treated] + donors].isna().any().any(), "NaN in HN pivot for treated/donors"

    pre  = wide[wide.index < LAUNCH_WEEK]
    post = wide[wide.index >= LAUNCH_WEEK]

    # LAUNCH_WEEK is Monday Nov 17 and hn.csv weeks are Mondays, so the first
    # post-period row should be launch week itself -- week12_gap indexes
    # gap[11] assuming that. Fail loudly instead of silently mis-indexing if a
    # future data refresh drops or shifts a week.
    assert post.index[0] == LAUNCH_WEEK, (
        f"post-period does not start at LAUNCH_WEEK ({post.index[0]} != {LAUNCH_WEEK}); "
        "week12_gap indexing would silently shift"
    )

    Z_treated = pre[treated].values          # (T_pre,)
    Z_donors  = pre[donors].values           # (T_pre, J)
    Y_treated = post[treated].values         # (T_post,)
    Y_donors  = post[donors].values          # (T_post, J)

    # -- Fit both variants ------------------------------------------------------
    variant_results = {}
    for name, fit_fn in FITTERS.items():
        fit = fit_fn(Z_treated, Z_donors, Y_treated, Y_donors)
        mspe_pass = (not np.isnan(fit["rel_mspe"])) and fit["rel_mspe"] < MSPE_TARGET

        perm = _permutation_test(pre, post, fit["mean_gap"], fit_fn, treated, donors)

        durable = bool(
            mspe_pass and perm["top_ranked"]
            and (fit["w12_gap"] is not None) and (fit["w12_gap"] > 0)
        )
        verdict = (
            "durable" if durable
            else "suggestive" if perm["top_ranked"] and (fit["w12_gap"] or 0) > 0
            else "not_supported"
        )

        variant_results[name] = {
            "fit":        fit,
            "mspe_pass":  mspe_pass,
            "perm":       perm,
            "durable":    durable,
            "verdict":    verdict,
        }

    # -- Choose primary variant --------------------------------------------------
    level_v    = variant_results["level"]
    demeaned_v = variant_results["demeaned"]
    primary_name = (
        "demeaned"
        if (demeaned_v["mspe_pass"] or demeaned_v["fit"]["rel_mspe"] < level_v["fit"]["rel_mspe"])
        else "level"
    )
    primary = variant_results[primary_name]

    inference_note = (
        f"Permutation p floor is {primary['perm']['min_p']:.2f} with "
        f"{len(primary['perm']['all_mean_gaps'])} units; 'top-ranked' is the strongest "
        "available claim."
    )

    # -- Report ---------------------------------------------------------------------
    print("=" * 65)
    print("Synthetic Control  --  HN Post Counts")
    print("=" * 65)
    print(f"  Treated     : {treated}  ({launch_name} launch {LAUNCH_DATE.date()})")
    print(f"  Donors      : {', '.join(donors)}")
    print(f"  Pre-period  : {pre.index.min().date()} to {pre.index.max().date()}  ({len(pre)} weeks)")
    print(f"  Post-period : {post.index.min().date()} to {post.index.max().date()}  ({len(post)} weeks)")

    for name in ("level", "demeaned"):
        v   = variant_results[name]
        fit = v["fit"]
        print()
        print(f"  --- Variant: {name} ---")
        print("  Donor weights:")
        for d, w in sorted(zip(donors, fit["weights"]), key=lambda x: -x[1]):
            bar = "-" * int(w * 30)
            print(f"    {d:<12} {w:.4f}  {bar}")
        if name == "demeaned":
            print(f"    intercept    {fit['intercept']:+.2f}")
        print(f"  Pre-period MSPE    : {fit['mspe']:.2f}  (RMSE = {fit['rmse']:.2f})")
        print(f"  Relative MSPE      : {fit['rel_mspe']:.4f}  "
              f"({'PASS < 0.05' if v['mspe_pass'] else 'WARN >= 0.05'})")
        print(f"  Mean post-period gap : {fit['mean_gap']:+.2f} posts/week")
        if fit["w12_gap"] is not None:
            print(f"  Week-12 gap          : {fit['w12_gap']:+.2f} posts/week")
        print(f"  Permutation p-value  : {v['perm']['p_perm']:.4f}  "
              f"(rank {v['perm']['rank']}/{len(v['perm']['all_mean_gaps'])})")
        print(f"  Top-ranked effect    : {'YES' if v['perm']['top_ranked'] else 'NO'}")
        print(f"  Verdict              : {v['verdict']}")
        print("  Placebo mean gaps (post-period):")
        for d, g in sorted(v["perm"]["placebo_gaps"].items(), key=lambda x: -x[1]):
            print(f"    {d:<12} {g:+.2f}")
        print(f"    {f'{treated} (treated)':<12} {fit['mean_gap']:+.2f}  - treated")

    print()
    print(f"  Primary variant : {primary_name}")
    print(f"  Overall verdict : {primary['verdict']}")
    print(f"  {inference_note}")

    # -- Plots ---------------------------------------------------------------------
    prim_fit = primary["fit"]

    all_dates  = list(pre.index) + list(post.index)
    all_actual = list(Z_treated) + list(Y_treated)
    all_synth  = list(prim_fit["synth_pre"]) + list(prim_fit["synth_post"])

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 8), sharex=False)
    fig.suptitle(f"Synthetic Control -- HN Posts: {launch_name} Launch ({LAUNCH_DATE.date()})",
                 fontsize=13, fontweight="bold")

    # Panel 1: treated vs synthetic treated (primary variant)
    ax1.plot(all_dates, all_actual, color="#2563eb", lw=2.5, label=f"{treated} (actual)")
    ax1.plot(all_dates, all_synth,  color="#f97316", lw=1.8, ls="--",
              label=f"Synthetic {treated} ({primary_name})")
    ax1.axvline(LAUNCH_WEEK, color="#dc2626", lw=1.5, ls=":",
                label=f"Launch week ({LAUNCH_WEEK.date()})")
    ax1.axvspan(pre.index.min(), LAUNCH_WEEK, alpha=0.04, color="gray")
    ax1.set_ylabel("HN posts / week")
    ax1.set_title(f"{treated} vs Synthetic {treated} ({primary_name} fit)")
    ax1.legend(fontsize=9)
    ax1.grid(axis="y", lw=0.4, alpha=0.5)

    # Panel 2: gap paths -- treated (bold) + all placebo donors (thin gray), primary variant
    treated_gap_full = list(Z_treated - prim_fit["synth_pre"]) + list(prim_fit["gap"])
    fit_fn_primary = FITTERS[primary_name]
    placebo_paths = _placebo_full_gap_paths(pre, post, fit_fn_primary, treated, donors)
    for donor in donors:
        ax2.plot(all_dates, placebo_paths[donor], color="gray", lw=0.9, alpha=0.55)

    ax2.plot(all_dates, treated_gap_full, color="#2563eb", lw=2.5, label=f"{treated} (treated)")
    ax2.axvline(LAUNCH_WEEK, color="#dc2626", lw=1.5, ls=":")
    ax2.axhline(0, color="black", lw=0.8)
    w12_gap = prim_fit["w12_gap"]
    if w12_gap is not None:
        w12_date = post.index[11]
        ax2.scatter([w12_date], [w12_gap], color="#16a34a", zorder=5, s=80,
                    label=f"Week-12 gap ({w12_gap:+.1f})")
    ax2.set_ylabel("Gap (actual - synthetic)")
    ax2.set_title(
        f"Permutation Gaps ({primary_name})  |  p={primary['perm']['p_perm']:.3f} "
        f"(rank {primary['perm']['rank']}/{len(primary['perm']['all_mean_gaps'])})  "
        f"Verdict: {primary['verdict']}"
    )
    ax2.legend(fontsize=9)
    ax2.grid(axis="y", lw=0.4, alpha=0.5)

    # Rebuild legend with clean handles
    from matplotlib.lines import Line2D
    legend_handles = [
        Line2D([0], [0], color="#2563eb", lw=2.5, label=f"{treated} (treated)"),
        Line2D([0], [0], color="gray",    lw=0.9, label="Donor placebos"),
    ]
    if w12_gap is not None:
        legend_handles.append(
            Line2D([0], [0], marker="o", color="w", markerfacecolor="#16a34a",
                   markersize=8, label=f"Week-12 gap ({w12_gap:+.1f})")
        )
    ax2.legend(handles=legend_handles, fontsize=9)

    fig.autofmt_xdate(rotation=25)
    plt.tight_layout()
    plot_path = os.path.join(plots_dir, f"synthetic_control{out_suffix}.png")
    fig.savefig(plot_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"Plot saved    to {plot_path}")

    # -- Save -----------------------------------------------------------------------
    def _variant_json(v: dict) -> dict:
        fit = v["fit"]
        out = {
            "weights":        {d: round(float(w), 4) for d, w in zip(donors, fit["weights"])},
            "pre_mspe":       round(fit["mspe"], 4),
            "pre_rmse":       round(fit["rmse"], 4),
            "relative_mspe":  round(fit["rel_mspe"], 4),
            "mspe_pass":      bool(v["mspe_pass"]),
            "mean_post_gap":  round(fit["mean_gap"], 2),
            "week12_gap":     round(fit["w12_gap"], 2) if fit["w12_gap"] is not None else None,
            "permutation_p":  round(v["perm"]["p_perm"], 4),
            "min_p":          round(v["perm"]["min_p"], 4),
            "top_ranked":     bool(v["perm"]["top_ranked"]),
            "durable":        bool(v["durable"]),
            "verdict":        v["verdict"],
        }
        return out

    variants_json = {
        "level":    _variant_json(level_v),
        "demeaned": {**_variant_json(demeaned_v),
                     "intercept": round(float(demeaned_v["fit"]["intercept"]), 2)},
    }

    results = {
        "method":         "SyntheticControl",
        "treated":        treated,
        "donors":         donors,
        "launch_date":    str(LAUNCH_DATE.date()),
        "launch_week":    str(LAUNCH_WEEK.date()),
        "n_pre_weeks":    len(pre),
        "n_post_weeks":   len(post),
        # -- top-level keys populated from the PRIMARY variant, for backward
        #    compatibility with api/main.py and the frontend --
        "weights":        {d: round(float(w), 4) for d, w in zip(donors, prim_fit["weights"])},
        "pre_mspe":       round(prim_fit["mspe"], 4),
        "pre_rmse":       round(prim_fit["rmse"], 4),
        "relative_mspe":  round(prim_fit["rel_mspe"], 4),
        "mspe_pass":      bool(primary["mspe_pass"]),
        "mean_post_gap":  round(prim_fit["mean_gap"], 2),
        "week12_gap":     round(prim_fit["w12_gap"], 2) if prim_fit["w12_gap"] is not None else None,
        "permutation_p":  round(primary["perm"]["p_perm"], 4),
        "min_p":          round(primary["perm"]["min_p"], 4),
        "top_ranked":     bool(primary["perm"]["top_ranked"]),
        "durable":        bool(primary["durable"]),
        "verdict":        primary["verdict"],
        "inference_note": inference_note,
        "placebo_mean_gaps": {d: round(g, 2) for d, g in primary["perm"]["placebo_gaps"].items()},
        "weekly": [
            {
                "week":      str(post.index[i].date()),
                "actual":    int(Y_treated[i]),
                "synthetic": round(float(prim_fit["synth_post"][i]), 1),
                "gap":       round(float(prim_fit["gap"][i]), 1),
            }
            for i in range(len(post))
        ],
        # -- both variants, in full --
        "variants":        variants_json,
        "primary_variant": primary_name,
    }

    out = os.path.join(data_dir, f"synthetic_control_results{out_suffix}.json")
    with open(out, "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nResults saved to {out}")
    return results


if __name__ == "__main__":
    # -- Contamination audit ---------------------------------------------------
    # Checkable generalisation of the "Claude excluded because HN posts
    # exploded" judgment call: for every launch, audit every OTHER term in the
    # 6-term hn.csv candidate pool for a sharp level shift around ITS OWN
    # launch date (evergreen terms with no launch event are skipped).
    _hn_df = pd.read_csv(os.path.join(DATA_DIR, "hn.csv"), parse_dates=["week"])
    _all_terms = sorted(_hn_df["term"].unique())
    _term_to_launch_slug = {v: k for k, v in config.SC_TREATED_BY_LAUNCH.items()}

    print("=" * 65)
    print("Donor contamination audit (own-launch level-shift check)")
    print("=" * 65)
    for _slug in config.LAUNCHES:
        _treated_term = config.SC_TREATED_BY_LAUNCH[_slug]
        print(f"\n  For launch '{_slug}' (treated = {_treated_term}):")
        for _term in _all_terms:
            if _term == _treated_term:
                continue
            _own_slug = _term_to_launch_slug.get(_term)
            _own_launch_date = config.LAUNCHES[_own_slug]["date"] if _own_slug else None
            audit_donor_contamination(_term, _own_launch_date, _hn_df)

    # -- Precompute all 3 launch combos -----------------------------------------
    print()
    print("=" * 65)
    print("Precomputing SyntheticControl for all launches")
    print("=" * 65)
    for _slug in config.LAUNCHES:
        print(f"\n>>> {_slug} <<<")
        run(
            launch_slug=_slug,
            treated=config.SC_TREATED_BY_LAUNCH[_slug],
            donors=config.SC_DONOR_POOLS[_slug],
            out_suffix=f"_{_slug}",
        )

    # -- Also (re)write the unsuffixed default files for backward compatibility
    # with api/main.py and the frontend, which read synthetic_control_results.json
    # / synthetic_control.png with no suffix. This uses today's committed
    # default (gemini-3-pro) so those files are byte-for-byte the same data as
    # data/synthetic_control_results_gemini-3-pro.json above.
    print("\n>>> default (unsuffixed, gemini-3-pro) <<<")
    run()
