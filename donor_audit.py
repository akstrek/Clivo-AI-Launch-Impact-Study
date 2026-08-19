"""
donor_audit.py
---------------
Lightweight (pandas/numpy only -- no matplotlib, no config.py, no other
project module) home for the donor/covariate contamination audit originally
written inline in synthetic_control.py (see git history). Extracted so
config.py's event registry derivation (config.py -> event_selection.py ->
donor_audit.py) and synthetic_control.py itself can both call the SAME
implementation without either pulling in the other's heavier dependencies
(matplotlib, scipy.optimize) or risking a circular import -- synthetic_
control.py imports config.py, so config.py cannot safely import synthetic_
control.py back, but this module imports neither and can safely be imported
by both.

`audit_donor_contamination` generalises the original "Claude excluded
because its HN posts exploded" judgment call into a checkable diagnostic:
a candidate donor/covariate is flagged if ITS OWN post-launch mean deviates
sharply (z-score-style, > ~2 pre-launch std) from its own pre-launch mean.

`value_col` defaults to "post_count" so synthetic_control.py's existing
calls (against hn.csv) are unchanged; CausalImpact-side covariate auditing
passes value_col="interest" to run the identical check against trends.csv.
"""

import numpy as np
import pandas as pd


def audit_donor_contamination(term: str, launch_date: str | None, long_df: pd.DataFrame,
                               value_col: str = "post_count") -> dict:
    """Diagnostic: does `term`'s OWN series (pivoted from `long_df`, a
    week/term/value_col long-format frame) show a sharp post-launch level
    shift around `launch_date` (ITS OWN launch, not necessarily whatever
    launch is currently being analysed)?

    `launch_date` is None for genuinely evergreen terms with no launch event
    of their own (e.g. Llama, Mistral, DeepSeek) -- the check is skipped for
    those and `contaminated` is reported as False.

    Flags contamination when the term's post-(own-)launch mean exceeds its
    pre-(own-)launch mean by more than ~2 pre-period standard deviations
    (a z-score-style deviation check).
    """
    if launch_date is None:
        return {
            "term": term, "launch_date": None, "skipped": True,
            "contaminated": False,
        }

    wide = long_df.pivot(index="week", columns="term", values=value_col).sort_index()
    wide.columns.name = None

    if term not in wide.columns:
        # A registry entry can carry a `series` block (so it's a candidate
        # in another launch's donor/covariate pool per event_selection.py's
        # _registry_series()) before its data has actually landed in the
        # real CSV -- e.g. a Launchpad onboarding job has just written the
        # candidate's stub into events.json but the real collected data
        # still lives only in that job's staging directory, not here yet.
        # Treat "no data for this term in the frame we were given" as
        # contaminated/unusable rather than raising -- we genuinely cannot
        # vouch for a candidate we have no data to audit.
        return {
            "term": term, "launch_date": str(pd.Timestamp(launch_date).date()),
            "skipped": True, "contaminated": True,
            "reason": "no data for this term in the provided dataframe yet",
        }

    ld = pd.Timestamp(launch_date)
    lw = ld - pd.Timedelta(days=ld.dayofweek)

    series = wide[term]
    pre  = series[series.index < lw]
    post = series[series.index >= lw]

    pre_mean, pre_std   = float(pre.mean()),  float(pre.std())
    post_mean, post_std = float(post.mean()), float(post.std())
    z = (post_mean - pre_mean) / pre_std if pre_std > 0 else float("inf")
    contaminated = bool(z > 2.0)

    result = {
        "term":         term,
        "launch_date":  str(ld.date()),
        "launch_week":  str(lw.date()),
        "pre_mean":     round(pre_mean, 2),
        "pre_std":      round(pre_std, 2),
        "post_mean":    round(post_mean, 2),
        "post_std":     round(post_std, 2),
        "z":            round(z, 2) if np.isfinite(z) else None,
        "skipped":      False,
        "contaminated": contaminated,
    }
    print(
        f"  [audit] {term:<10} own-launch {result['launch_date']}  "
        f"pre={pre_mean:6.1f} (sd {pre_std:5.1f})  post={post_mean:6.1f}  "
        f"z={result['z']}  -> {'CONTAMINATED' if contaminated else 'ok'}"
    )
    return result
