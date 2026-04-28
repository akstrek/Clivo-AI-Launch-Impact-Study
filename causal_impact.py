"""
causal_impact.py
----------------
First-differenced OLS counterfactual on monthly Google Trends data:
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
CI on mean effect via bootstrap (5 000 resamples).

Placebo: same first-diff procedure applied to "Claude AI" ~ delta_Gemini_AI.
Durable lift: effect at month 3 post-launch (approx week-12 analog).
"""

import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

PLOTS_DIR = os.path.join(os.path.dirname(__file__), "plots")
os.makedirs(PLOTS_DIR, exist_ok=True)

DATA_DIR     = os.path.join(os.path.dirname(__file__), "data")
LAUNCH_DATE  = pd.Timestamp("2025-08-07")
LAUNCH_MONTH = pd.Timestamp("2025-08-01")
PRE_START    = pd.Timestamp("2023-01-01")
N_BOOT       = 5_000
TREATED      = "ChatGPT"
COVARIATES   = ["Claude AI", "Gemini AI"]

# -- Load & pivot ---------------------------------------------------------------
tr   = pd.read_csv(os.path.join(DATA_DIR, "trends.csv"), parse_dates=["week"])
wide = tr.pivot(index="week", columns="term", values="interest").sort_index()
wide.columns.name = None
wide = wide[wide.index >= PRE_START]

pre  = wide[wide.index < LAUNCH_MONTH]
post = wide[wide.index >= LAUNCH_MONTH]

# -- First differences ----------------------------------------------------------
d_wide = wide.diff().dropna()          # monthly changes; first row becomes NaN
d_pre  = d_wide[d_wide.index < LAUNCH_MONTH]
d_post = d_wide[d_wide.index >= LAUNCH_MONTH]

def _col(s):
    return s.replace(" ", "_")

d_pre_f  = d_pre.rename(columns=_col)
d_post_f = d_post.rename(columns=_col)

# -- Fit OLS on pre-period changes ----------------------------------------------
model = smf.ols("ChatGPT ~ Claude_AI + Gemini_AI", data=d_pre_f).fit()

d_pred_res  = model.get_prediction(exog=d_post_f[["Claude_AI", "Gemini_AI"]])
d_pred_df   = d_pred_res.summary_frame(alpha=0.05)
pred_deltas = d_pred_df["mean"].values

# Accumulate from last pre-period observation to recover counterfactual levels
last_pre       = float(pre[TREATED].iloc[-1])
counterfactual = last_pre + np.cumsum(pred_deltas)
actual         = post[TREATED].values
effect         = actual - counterfactual
mean_effect    = effect.mean()

rng        = np.random.default_rng(42)
boot_means = rng.choice(effect, size=(N_BOOT, len(effect)), replace=True).mean(axis=1)
ci_lo_eff  = float(np.percentile(boot_means, 2.5))
ci_hi_eff  = float(np.percentile(boot_means, 97.5))
significant = ci_lo_eff > 0 or ci_hi_eff < 0

# -- Month-3 durable lift -------------------------------------------------------
durable   = None
m3_effect = None
if len(post) >= 3:
    m3_effect = float(effect[2])
    durable   = significant and (
        (mean_effect > 0 and m3_effect > 0) or (mean_effect < 0 and m3_effect < 0)
    )

# -- Print results --------------------------------------------------------------
print("=" * 65)
print("CausalImpact (First-Diff OLS)  --  Google Trends (monthly)")
print("=" * 65)
print(f"  Treatment  : {TREATED}  (GPT-5 launch {LAUNCH_DATE.date()})")
print(f"  Covariates : {', '.join(COVARIATES)}")
print(f"  Pre-period : {pre.index.min().date()} to {pre.index.max().date()}  ({len(pre)} months)")
print(f"  Post-period: {post.index.min().date()} to {post.index.max().date()}  ({len(post)} months)")
print(f"  First-diff R2 (pre) : {model.rsquared:.3f}")
print()
print(f"  Last pre-period level    : {last_pre:.0f}")
print(f"  Mean post-period effect  : {mean_effect:+.2f} index points")
print(f"  95% CI (boot)            : [{ci_lo_eff:+.2f}, {ci_hi_eff:+.2f}]")
print(f"  Significant              : {'YES' if significant else 'NO'}")
if m3_effect is not None:
    print(f"  Month-3 effect           : {m3_effect:+.2f} index points")
    print(f"  Durable lift             : {'YES -- DURABLE' if durable else 'NO -- SPIKE-AND-FADE'}")

print()
print("  Month-by-month breakdown:")
print(f"  {'Month':<12} {'Actual':>8} {'Counter':>8} {'Effect':>8} {'Pred-delta':>10}")
for i, dt in enumerate(post.index):
    print(f"  {str(dt.date()):<12} {actual[i]:>8.1f} {counterfactual[i]:>8.1f} "
          f"{effect[i]:>+8.1f} {pred_deltas[i]:>+10.1f}")

# -- Placebo: Claude AI ---------------------------------------------------------
print()
print("-- Placebo Test (Claude AI as treated, first-diff) -----------")

p_model  = smf.ols("Claude_AI ~ Gemini_AI", data=d_pre_f).fit()
p_pred   = p_model.get_prediction(exog=d_post_f[["Gemini_AI"]])
p_df     = p_pred.summary_frame(alpha=0.05)
last_pre_p = float(pre["Claude AI"].iloc[-1])
cf_claude  = last_pre_p + np.cumsum(p_df["mean"].values)
p_actual   = post["Claude AI"].values
p_effect   = p_actual - cf_claude
p_mean     = p_effect.mean()
p_boots    = rng.choice(p_effect, size=(N_BOOT, len(p_effect)), replace=True).mean(axis=1)
p_ci       = (float(np.percentile(p_boots, 2.5)), float(np.percentile(p_boots, 97.5)))
p_sig      = p_ci[0] > 0 or p_ci[1] < 0

print(f"  Mean effect on Claude AI : {p_mean:+.2f} index points")
print(f"  95% CI (boot)            : [{p_ci[0]:+.2f}, {p_ci[1]:+.2f}]")
print(f"  Placebo                  : "
      f"{'FAIL -- spurious effect' if p_sig else 'PASS -- no significant effect (expected)'}")

# -- Plots ---------------------------------------------------------------------
pre_actual = pre[TREATED].values
pre_dates  = list(pre.index)
post_dates = list(post.index)

# Bootstrap uncertainty band on the accumulated counterfactual
resid_std  = float(np.sqrt(model.mse_resid))
boot_cfs   = np.array([
    last_pre + np.cumsum(pred_deltas + rng.normal(0, resid_std, len(pred_deltas)))
    for _ in range(500)
])
cf_band_lo = np.percentile(boot_cfs, 2.5,  axis=0)
cf_band_hi = np.percentile(boot_cfs, 97.5, axis=0)

fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 8), sharex=False)
fig.suptitle(
    "CausalImpact (First-Diff) -- ChatGPT Trends: GPT-5 Launch (2025-08-07)",
    fontsize=13, fontweight="bold"
)

# Panel 1: actual vs counterfactual
ax1.plot(pre_dates,  pre_actual,     color="#2563eb", lw=2, label="Actual (ChatGPT)")
ax1.plot(post_dates, actual,          color="#2563eb", lw=2)
ax1.plot(post_dates, counterfactual,  color="#f97316", lw=1.8, ls="--",
         label="Counterfactual (accumulated first-diff)")
ax1.fill_between(post_dates, cf_band_lo, cf_band_hi,
                 alpha=0.15, color="#f97316", label="95% counterfactual band")
ax1.axvline(LAUNCH_MONTH, color="#dc2626", lw=1.5, ls=":",
            label=f"Launch ({LAUNCH_DATE.date()})")
ax1.axvspan(pre.index.min(), LAUNCH_MONTH, alpha=0.04, color="gray")
ax1.set_ylabel("Interest index (0-100)")
ax1.set_title("Actual vs Counterfactual -- Google Trends")
ax1.legend(fontsize=9)
ax1.grid(axis="y", lw=0.4, alpha=0.5)

# Panel 2: monthly effects
ax2.bar(post_dates, effect,
        color=["#16a34a" if e > 0 else "#dc2626" for e in effect],
        alpha=0.75, label="Monthly effect")
ax2.axhline(mean_effect, color="#2563eb", lw=1.5, ls="--",
            label=f"Mean effect ({mean_effect:+.1f})")
ax2.axhspan(ci_lo_eff, ci_hi_eff, alpha=0.15, color="#2563eb",
            label=f"95% CI [{ci_lo_eff:+.1f}, {ci_hi_eff:+.1f}]")
ax2.axhline(0, color="black", lw=0.8)
if m3_effect is not None:
    ax2.scatter([post_dates[2]], [m3_effect], color="#7c3aed", zorder=5, s=80,
                label=f"Month-3 effect ({m3_effect:+.1f})")
ax2.set_ylabel("Effect (actual - counterfactual)")
ax2.set_title(
    f"Post-period Effect  |  Mean: {mean_effect:+.1f}  Significant: {'YES' if significant else 'NO'}"
)
ax2.legend(fontsize=9)
ax2.grid(axis="y", lw=0.4, alpha=0.5)

fig.autofmt_xdate(rotation=25)
plt.tight_layout()
plot_path = os.path.join(PLOTS_DIR, "causal_impact.png")
fig.savefig(plot_path, dpi=150, bbox_inches="tight")
plt.close(fig)
print(f"Plot saved    to {plot_path}")

# -- Save -----------------------------------------------------------------------
results = {
    "method":           "CausalImpact_FirstDiff_OLS",
    "treated_series":   TREATED,
    "covariates":       COVARIATES,
    "launch_date":      str(LAUNCH_DATE.date()),
    "pre_start":        str(PRE_START.date()),
    "n_pre_months":     len(pre),
    "n_post_months":    len(post),
    "first_diff_r2":    round(float(model.rsquared), 4),
    "last_pre_level":   round(last_pre, 1),
    "mean_effect":      round(mean_effect, 2),
    "ci_95":            [round(ci_lo_eff, 2), round(ci_hi_eff, 2)],
    "significant":      bool(significant),
    "month3_effect":    round(m3_effect, 2) if m3_effect is not None else None,
    "durable":          bool(durable) if durable is not None else None,
    "monthly": [
        {
            "month":           str(post.index[i].date()),
            "actual":          round(float(actual[i]), 1),
            "counterfactual":  round(float(counterfactual[i]), 1),
            "effect":          round(float(effect[i]), 1),
            "predicted_delta": round(float(pred_deltas[i]), 1),
        }
        for i in range(len(post))
    ],
    "placebo": {
        "series":      "Claude AI",
        "mean_effect": round(p_mean, 2),
        "ci_95":       [round(p_ci[0], 2), round(p_ci[1], 2)],
        "significant": bool(p_sig),
        "pass":        not p_sig,
    },
}

out = os.path.join(DATA_DIR, "causal_impact_results.json")
with open(out, "w") as f:
    json.dump(results, f, indent=2)
print(f"\nResults saved to {out}")
