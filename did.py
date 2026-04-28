"""
did.py
------
Difference-in-Differences:
  Treatment : anthropics/anthropic-sdk-python  (Claude Opus 4 -- 2025-05-22)
  Control   : mistralai/client-python          (no event in window)
  Outcome   : weekly stars_added
  Window    : all available pre-period + full available post-period
  SE        : HC3 heteroskedasticity-robust
  Validity  : parallel trends test (pre-period time x treated interaction)
  Durable   : week-12 gap vs pre-period baseline (one-sample t-test)
"""

import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats

PLOTS_DIR = os.path.join(os.path.dirname(__file__), "plots")
os.makedirs(PLOTS_DIR, exist_ok=True)

DATA_DIR    = os.path.join(os.path.dirname(__file__), "data")
LAUNCH_DATE = pd.Timestamp("2025-05-22")
# Align to Monday of the launch week
LAUNCH_WEEK = LAUNCH_DATE - pd.Timedelta(days=LAUNCH_DATE.dayofweek)
POST_WEEKS  = 12
TREATMENT   = "anthropics/anthropic-sdk-python"
CONTROL     = "mistralai/client-python"

# -- Load & window --------------------------------------------------------------
gh  = pd.read_csv(os.path.join(DATA_DIR, "github.csv"), parse_dates=["week"])
df  = gh[gh["repo"].isin([TREATMENT, CONTROL])].copy()

df = df.copy()

df["treated"]      = (df["repo"] == TREATMENT).astype(int)
df["post"]         = (df["week"] >= LAUNCH_WEEK).astype(int)
df["treated_post"] = df["treated"] * df["post"]
# Week index from the earliest common date
t0      = df["week"].min()
df["t"] = ((df["week"] - t0) / pd.Timedelta("7D")).round().astype(int)

pre  = df[df["post"] == 0]
post = df[df["post"] == 1]

# -- DiD regression -------------------------------------------------------------
model = smf.ols(
    "stars_added ~ treated + post + treated_post", data=df
).fit(cov_type="HC3")

delta   = model.params["treated_post"]
se      = model.bse["treated_post"]
pval    = model.pvalues["treated_post"]
ci_lo, ci_hi = model.conf_int().loc["treated_post"]

print("=" * 65)
print("Difference-in-Differences  --  GitHub Stars")
print("=" * 65)
print(f"  Treatment : {TREATMENT}")
print(f"  Control   : {CONTROL}")
print(f"  Launch    : {LAUNCH_DATE.date()}  (week of {LAUNCH_WEEK.date()})")
print(f"  Pre obs   : {len(pre)} rows ({pre['week'].min().date()} to {pre['week'].max().date()})")
print(f"  Post obs  : {len(post)} rows ({post['week'].min().date()} to {post['week'].max().date()})")
print()
print(f"  DiD estimate : {delta:+.1f} stars/week")
print(f"  Std error    : {se:.2f}  (HC3 robust)")
print(f"  95% CI       : [{ci_lo:+.1f}, {ci_hi:+.1f}]")
sig = pval < 0.05
print(f"  p-value      : {pval:.4f}  ({'significant' if sig else 'not significant'} at alpha=0.05)")

# -- Parallel trends (pre-period time x treated interaction) --------------------
pt    = smf.ols("stars_added ~ t * treated", data=pre).fit()
# statsmodels renders the interaction as "t:treated"
pt_key = next(
    (k for k in pt.params.index if ":" in k and "t" in k and "treated" in k),
    None
)
pt_coef = float(pt.params[pt_key])  if pt_key else float("nan")
pt_pval = float(pt.pvalues[pt_key]) if pt_key else float("nan")
pt_pass = (not np.isnan(pt_pval)) and pt_pval >= 0.10

print()
print("-- Parallel Trends Test (pre-period) --------------------------")
print(f"  Time x Treated coef : {pt_coef:+.4f}")
print(f"  p-value             : {pt_pval:.4f}  "
      f"({'PASS -- trends parallel (p>=0.10)' if pt_pass else 'WARN -- trends may diverge (p<0.10)'})")

# -- Durable lift: week-12 gap vs pre-period baseline --------------------------
pivot = (
    df.pivot_table(index="week", columns="repo", values="stars_added")
      .rename(columns={TREATMENT: "treat", CONTROL: "ctrl"})
)
pivot["gap"] = pivot["treat"] - pivot["ctrl"]

pre_gap  = pivot.loc[pivot.index < LAUNCH_WEEK, "gap"].dropna()
post_gap = pivot.loc[pivot.index >= LAUNCH_WEEK, "gap"].dropna()

# Week-12 = the 12th post-launch week (index 11 if 0-based)
w12_date = LAUNCH_WEEK + pd.Timedelta(weeks=11)
w12_gap  = float(pivot.loc[w12_date, "gap"]) if w12_date in pivot.index else float("nan")

if not np.isnan(w12_gap):
    t_stat, t_pval_w12 = stats.ttest_1samp(pre_gap, popmean=w12_gap)
    durable = t_pval_w12 < 0.05
else:
    t_stat = t_pval_w12 = float("nan")
    durable = False

print()
print("-- Durable Lift (week 12 post-launch) -------------------------")
print(f"  Pre-period mean gap  : {pre_gap.mean():+.1f} stars/week")
print(f"  Post-period mean gap : {post_gap.mean():+.1f} stars/week")
if not np.isnan(w12_gap):
    print(f"  Week-12 gap          : {w12_gap:+.1f} stars/week")
    print(f"  t-stat (vs pre mean) : {t_stat:+.3f}  p={t_pval_w12:.4f}")
    print(f"  Classification       : {'DURABLE' if durable else 'SPIKE-AND-FADE'}")
else:
    print("  Week-12 data not yet available in dataset.")

# -- Plots ---------------------------------------------------------------------
fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 8), sharex=False)
fig.suptitle("DiD -- GitHub Stars: Claude Opus 4 Launch (2025-05-22)", fontsize=13, fontweight="bold")

# Panel 1: raw series
treat_series = df[df["repo"] == TREATMENT].set_index("week")["stars_added"]
ctrl_series  = df[df["repo"] == CONTROL].set_index("week")["stars_added"]

ax1.plot(treat_series.index, treat_series.values, color="#2563eb", lw=2,
         label="Treatment (anthropic-sdk-python)")
ax1.plot(ctrl_series.index, ctrl_series.values, color="#f97316", lw=2, ls="--",
         label="Control (mistralai/client-python)")
ax1.axvline(LAUNCH_WEEK, color="#dc2626", lw=1.5, ls=":", label=f"Launch week ({LAUNCH_WEEK.date()})")
ax1.axvspan(df["week"].min(), LAUNCH_WEEK, alpha=0.04, color="gray")
ax1.set_ylabel("Stars added / week")
ax1.set_title("Weekly Stars -- Treatment vs Control")
ax1.legend(fontsize=9)
ax1.yaxis.set_major_locator(mticker.MaxNLocator(integer=True))
ax1.grid(axis="y", lw=0.4, alpha=0.5)

# Panel 2: gap series + DiD annotation
ax2.plot(pivot.index, pivot["gap"].values, color="#7c3aed", lw=2, label="Gap (treat - ctrl)")
ax2.axhline(float(pre_gap.mean()), color="gray", lw=1, ls="--", label=f"Pre-period mean gap ({pre_gap.mean():+.1f})")
ax2.axvline(LAUNCH_WEEK, color="#dc2626", lw=1.5, ls=":", label=f"Launch week")
if not np.isnan(w12_gap):
    ax2.scatter([w12_date], [w12_gap], color="#16a34a", zorder=5,
                label=f"Week-12 gap ({w12_gap:+.1f})", s=70)
# DiD estimate band
ax2.axhspan(float(pre_gap.mean()) + ci_lo, float(pre_gap.mean()) + ci_hi,
            alpha=0.12, color="#2563eb", label=f"DiD 95% CI [{ci_lo:+.1f}, {ci_hi:+.1f}]")
ax2.axhspan(float(pre_gap.mean()), float(pre_gap.mean()) + delta,
            alpha=0.20, color="#16a34a")
ax2.axhline(0, color="black", lw=0.6)
ax2.set_ylabel("Stars/week (treat - ctrl)")
ax2.set_title(f"Gap Series  |  DiD estimate: {delta:+.1f} stars/week  (p={pval:.4f})")
ax2.legend(fontsize=9)
ax2.grid(axis="y", lw=0.4, alpha=0.5)

fig.autofmt_xdate(rotation=25)
plt.tight_layout()
plot_path = os.path.join(PLOTS_DIR, "did.png")
fig.savefig(plot_path, dpi=150, bbox_inches="tight")
plt.close(fig)
print(f"Plot saved    to {plot_path}")

# -- Save results ---------------------------------------------------------------
results = {
    "method":     "DiD",
    "treatment":  TREATMENT,
    "control":    CONTROL,
    "launch_date": str(LAUNCH_DATE.date()),
    "launch_week": str(LAUNCH_WEEK.date()),
    "n_pre":       int(len(pre) // 2),
    "n_post":      int(len(post) // 2),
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

out = os.path.join(DATA_DIR, "did_results.json")
with open(out, "w") as f:
    json.dump(results, f, indent=2)
print(f"\nResults saved to {out}")
