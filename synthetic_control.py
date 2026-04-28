"""
synthetic_control.py
--------------------
Synthetic Control:
  Treated  : "Gemini" HN post count  (Gemini 3 Pro launch -- 2025-11-18)
  Donors   : GPT-5, Llama, Mistral, DeepSeek
  Pre-period: 2025-01-06 to week before launch (~44 weeks)
  Post-period: launch week onward (~22 weeks)

Validity:
  - Pre-period MSPE relative to treated mean (< 5% target)
  - Permutation inference: rank treated post-period gap vs all donor placebos
    Note: with 4 donors + 1 treated = 5 units, min achievable p = 1/5 = 0.20
    Claude excluded: its HN posts exploded 78->565/week post-Nov 2025 due to its
    own independent launch event, which would contaminate the synthetic control.

Durable lift: week-12 post-launch gap still positive and treated is top-ranked donor.
"""

import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.optimize import Bounds, minimize

PLOTS_DIR = os.path.join(os.path.dirname(__file__), "plots")
os.makedirs(PLOTS_DIR, exist_ok=True)

DATA_DIR    = os.path.join(os.path.dirname(__file__), "data")
LAUNCH_DATE = pd.Timestamp("2025-11-18")
LAUNCH_WEEK = LAUNCH_DATE - pd.Timedelta(days=LAUNCH_DATE.dayofweek)  # Mon Nov 17
TREATED     = "Gemini"
DONORS      = ["GPT-5", "Llama", "Mistral", "DeepSeek"]


def _synth_weights(Z_treated: np.ndarray, Z_donors: np.ndarray) -> np.ndarray:
    """Find w (sum=1, w>=0) minimising ||Z_treated - Z_donors @ w||2."""
    J   = Z_donors.shape[1]
    res = minimize(
        fun=lambda w: np.sum((Z_treated - Z_donors @ w) ** 2),
        x0=np.ones(J) / J,
        method="SLSQP",
        bounds=Bounds(lb=0.0, ub=1.0),
        constraints=[{"type": "eq", "fun": lambda w: w.sum() - 1}],
        options={"ftol": 1e-12, "maxiter": 2000},
    )
    return res.x


# -- Load & pivot ---------------------------------------------------------------
hn   = pd.read_csv(os.path.join(DATA_DIR, "hn.csv"), parse_dates=["week"])
wide = hn.pivot(index="week", columns="term", values="post_count").sort_index()
wide.columns.name = None

pre  = wide[wide.index < LAUNCH_WEEK]
post = wide[wide.index >= LAUNCH_WEEK]

Z_treated = pre[TREATED].values          # (T_pre,)
Z_donors  = pre[DONORS].values           # (T_pre, J)
Y_treated = post[TREATED].values         # (T_post,)
Y_donors  = post[DONORS].values          # (T_post, J)

# -- Optimal weights ------------------------------------------------------------
w_opt = _synth_weights(Z_treated, Z_donors)

# -- Pre-period fit quality -----------------------------------------------------
synth_pre = Z_donors @ w_opt
mspe      = float(np.mean((Z_treated - synth_pre) ** 2))
rmse      = float(np.sqrt(mspe))
mean_pre  = float(Z_treated.mean())
rel_mspe  = mspe / (mean_pre ** 2) if mean_pre > 0 else float("nan")

# -- Post-period effect ---------------------------------------------------------
synth_post = Y_donors @ w_opt
gap        = Y_treated - synth_post
mean_gap   = float(gap.mean())

# Week-12 gap (12th post-launch week, 0-indexed to index 11)
w12_gap = float(gap[11]) if len(gap) >= 12 else None

# -- Permutation inference ------------------------------------------------------
# For each donor: treat it as the "treated", use the rest + actual treated as donors
placebo_gaps = {}
for i, donor in enumerate(DONORS):
    pool     = [TREATED] + [d for d in DONORS if d != donor]
    Zp       = pre[donor].values
    Dp_pre   = pre[pool].values
    wp       = _synth_weights(Zp, Dp_pre)
    Yp_act   = post[donor].values
    Dp_post  = post[pool].values
    gap_p    = Yp_act - Dp_post @ wp
    placebo_gaps[donor] = float(gap_p.mean())

# Rank: how many units (treated + all donors) have post-gap >= treated's gap?
all_mean_gaps = [mean_gap] + list(placebo_gaps.values())
rank          = sum(g >= mean_gap for g in all_mean_gaps)   # 1 = largest
p_perm        = rank / len(all_mean_gaps)
min_p         = 1 / len(all_mean_gaps)
top_ranked    = rank == 1

durable = (w12_gap is not None) and (w12_gap > 0) and top_ranked

# -- Report ---------------------------------------------------------------------
print("=" * 65)
print("Synthetic Control  --  HN Post Counts")
print("=" * 65)
print(f"  Treated     : {TREATED}  (Gemini 3 Pro launch {LAUNCH_DATE.date()})")
print(f"  Donors      : {', '.join(DONORS)}")
print(f"  Pre-period  : {pre.index.min().date()} to {pre.index.max().date()}  ({len(pre)} weeks)")
print(f"  Post-period : {post.index.min().date()} to {post.index.max().date()}  ({len(post)} weeks)")
print()
print("  Optimal donor weights:")
for d, w in sorted(zip(DONORS, w_opt), key=lambda x: -x[1]):
    bar = "-" * int(w * 30)
    print(f"    {d:<12} {w:.4f}  {bar}")
print()
mspe_pass = (not np.isnan(rel_mspe)) and rel_mspe < 0.05
print(f"  Pre-period MSPE    : {mspe:.2f}  (RMSE = {rmse:.2f})")
print(f"  Relative MSPE      : {rel_mspe:.4f}  ({'PASS < 0.05' if mspe_pass else 'WARN >= 0.05'})")
print()
print(f"  Mean post-period gap : {mean_gap:+.2f} posts/week")
if w12_gap is not None:
    print(f"  Week-12 gap          : {w12_gap:+.2f} posts/week")
print()
print(f"  Permutation p-value  : {p_perm:.4f}  (rank {rank}/{len(all_mean_gaps)})")
print(f"  Min achievable p     : {min_p:.4f}  (only {len(all_mean_gaps)} units in pool)")
print(f"  Top-ranked effect    : {'YES' if top_ranked else 'NO'}")
print(f"  Durable lift         : {'YES -- DURABLE' if durable else 'NO -- SPIKE-AND-FADE or not top-ranked'}")
print()
print("  Placebo mean gaps (post-period):")
for d, g in sorted(placebo_gaps.items(), key=lambda x: -x[1]):
    marker = " - treated" if False else ""
    print(f"    {d:<12} {g:+.2f}")
print(f"    {'Gemini (treated)':<12} {mean_gap:+.2f}  - treated")

# -- Plots ---------------------------------------------------------------------
all_dates  = list(pre.index) + list(post.index)
all_actual = list(Z_treated) + list(Y_treated)
all_synth  = list(synth_pre) + list(synth_post)

fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 8), sharex=False)
fig.suptitle("Synthetic Control -- HN Posts: Gemini 3 Pro Launch (2025-11-18)",
             fontsize=13, fontweight="bold")

# Panel 1: Gemini vs synthetic Gemini
ax1.plot(all_dates, all_actual, color="#2563eb", lw=2.5, label="Gemini (actual)")
ax1.plot(all_dates, all_synth,  color="#f97316", lw=1.8, ls="--", label="Synthetic Gemini")
ax1.axvline(LAUNCH_WEEK, color="#dc2626", lw=1.5, ls=":",
            label=f"Launch week ({LAUNCH_WEEK.date()})")
ax1.axvspan(pre.index.min(), LAUNCH_WEEK, alpha=0.04, color="gray")
ax1.set_ylabel("HN posts / week")
ax1.set_title("Gemini vs Synthetic Gemini")
ax1.legend(fontsize=9)
ax1.grid(axis="y", lw=0.4, alpha=0.5)

# Panel 2: gap paths -- treated (bold) + all placebo donors (thin gray)
# Compute per-week gap for each donor placebo
post_dates = list(post.index)
pre_dates  = list(pre.index)

treated_gap_full = list(Z_treated - synth_pre) + list(gap)

for donor in DONORS:
    pool    = [TREATED] + [d for d in DONORS if d != donor]
    Zp      = pre[donor].values
    Dp_pre  = pre[pool].values
    wp      = _synth_weights(Zp, Dp_pre)
    Yp_act  = post[donor].values
    Dp_post = post[pool].values
    pre_gap_p  = Zp - Dp_pre @ wp
    post_gap_p = Yp_act - Dp_post @ wp
    full_gap_p = list(pre_gap_p) + list(post_gap_p)
    ax2.plot(all_dates, full_gap_p, color="gray", lw=0.9, alpha=0.55)

ax2.plot(all_dates, treated_gap_full, color="#2563eb", lw=2.5, label="Gemini (treated)")
ax2.axvline(LAUNCH_WEEK, color="#dc2626", lw=1.5, ls=":")
ax2.axhline(0, color="black", lw=0.8)
if w12_gap is not None:
    w12_date = post.index[11]
    ax2.scatter([w12_date], [w12_gap], color="#16a34a", zorder=5, s=80,
                label=f"Week-12 gap ({w12_gap:+.1f})")
ax2.set_ylabel("Gap (actual - synthetic)")
ax2.set_title(
    f"Permutation Gaps  |  p={p_perm:.3f} (rank {rank}/{len(all_mean_gaps)})  "
    f"Durable: {'YES' if durable else 'NO'}"
)
ax2.legend(fontsize=9)
ax2.grid(axis="y", lw=0.4, alpha=0.5)

# Rebuild legend with clean handles
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
legend_handles = [
    Line2D([0], [0], color="#2563eb", lw=2.5, label="Gemini (treated)"),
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
plot_path = os.path.join(PLOTS_DIR, "synthetic_control.png")
fig.savefig(plot_path, dpi=150, bbox_inches="tight")
plt.close(fig)
print(f"Plot saved    to {plot_path}")

# -- Save -----------------------------------------------------------------------
results = {
    "method":         "SyntheticControl",
    "treated":        TREATED,
    "donors":         DONORS,
    "launch_date":    str(LAUNCH_DATE.date()),
    "launch_week":    str(LAUNCH_WEEK.date()),
    "n_pre_weeks":    len(pre),
    "n_post_weeks":   len(post),
    "weights":        {d: round(float(w), 4) for d, w in zip(DONORS, w_opt)},
    "pre_mspe":       round(mspe, 4),
    "pre_rmse":       round(rmse, 4),
    "relative_mspe":  round(rel_mspe, 4),
    "mspe_pass":      bool(mspe_pass),
    "mean_post_gap":  round(mean_gap, 2),
    "week12_gap":     round(w12_gap, 2) if w12_gap is not None else None,
    "permutation_p":  round(p_perm, 4),
    "min_p":          round(min_p, 4),
    "top_ranked":     bool(top_ranked),
    "durable":        bool(durable),
    "placebo_mean_gaps": {d: round(g, 2) for d, g in placebo_gaps.items()},
    "weekly": [
        {
            "week":      str(post.index[i].date()),
            "actual":    int(Y_treated[i]),
            "synthetic": round(float(synth_post[i]), 1),
            "gap":       round(float(gap[i]), 1),
        }
        for i in range(len(post))
    ],
}

out = os.path.join(DATA_DIR, "synthetic_control_results.json")
with open(out, "w") as f:
    json.dump(results, f, indent=2)
print(f"\nResults saved to {out}")
