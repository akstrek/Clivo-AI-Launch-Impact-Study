"""
trends_signals.py
-----------------
Fetch weekly Google Trends interest-over-time for AI assistant search terms,
2025-01-01 to today.

Terms chosen to support the CausalImpact analysis:
  Treatment series : "ChatGPT"   (GPT-5 launch Aug 7 2025)
  Covariate 1      : "Claude AI" (BSTS control)
  Covariate 2      : "Gemini AI" (BSTS control)

pytrends returns a 0–100 relative index per query batch.  To keep the three
series on a comparable scale they are fetched in a single batch (Google
normalises within the batch).

Output: data/trends.csv
Columns: week (YYYY-MM-DD Monday), term, interest
"""

import os
import time
from datetime import date

import pandas as pd
from pytrends.request import TrendReq

import config

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

# Derived from events.json (registry-driven, Phase 2): every launch's own
# `trends` series term, union'd across the whole registry. Today this is
# exactly the 3 real launches' terms (the 7 name+date-only stub launches
# contribute nothing -- they have no `series` block yet). Content-equivalent
# to the old hardcoded ["ChatGPT", "Claude AI", "Gemini AI"] (verified via a
# sorted-set dry-run check -- fetch order doesn't affect Google Trends'
# within-batch normalization).
TERMS = config.trends_terms()

# pytrends timeframe string — 'today 5-y' gives weekly data going back 5 years;
# we filter to 2025+ afterwards so the pre-2025 rows are available for
# pre-period parallel-trends diagnostics if needed.
# Defaults to today so a plain re-run always pulls the latest available week;
# override via CLIVO_END_DATE (YYYY-MM-DD) to pin a specific end date instead
# (e.g. to reproduce a past run exactly).
TIMEFRAME = f"2020-01-01 {os.environ.get('CLIVO_END_DATE', date.today().isoformat())}"

# Google Trends rate-limits aggressively; back off between retries.
MAX_RETRIES = 5
RETRY_SLEEP = 65   # seconds — GT blocks are typically ~60s


# ---------------------------------------------------------------------------
# Fetch
# ---------------------------------------------------------------------------

def fetch_trends(terms: list[str], timeframe: str) -> pd.DataFrame:
    pytrends = TrendReq(hl="en-US", tz=0, timeout=(10, 30))
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            pytrends.build_payload(terms, cat=0, timeframe=timeframe, geo="")
            df = pytrends.interest_over_time()
            if df.empty:
                raise ValueError("Empty response from Google Trends")
            return df
        except Exception as exc:
            print(f"  Attempt {attempt}/{MAX_RETRIES} failed: {exc}")
            if attempt < MAX_RETRIES:
                print(f"  Sleeping {RETRY_SLEEP}s before retry …")
                time.sleep(RETRY_SLEEP)
    raise RuntimeError("All Trends fetch attempts failed.")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    print(f"Fetching Google Trends for: {TERMS}")
    print(f"Timeframe: {TIMEFRAME}\n")

    raw = fetch_trends(TERMS, TIMEFRAME)

    # Drop the 'isPartial' column Google sometimes appends
    if "isPartial" in raw.columns:
        raw = raw.drop(columns=["isPartial"])

    # Pivot to long format
    df_long = (
        raw
        .reset_index()
        .rename(columns={"date": "week"})
        .melt(id_vars="week", var_name="term", value_name="interest")
    )

    df_long["week"] = pd.to_datetime(df_long["week"]).dt.strftime("%Y-%m-%d")
    df_long = df_long.sort_values(["term", "week"]).reset_index(drop=True)

    # Save full history (pre-2025 rows useful for pre-trend diagnostics)
    out_path = config.DATA_DIR / "trends.csv"
    df_long.to_csv(out_path, index=False)

    # -----------------------------------------------------------------------
    # Summary (2025+ only for the target analysis window)
    # -----------------------------------------------------------------------

    df_2025 = df_long[df_long["week"] >= "2025-01-01"]

    print(f"Saved → {out_path}")
    print(f"Shape (full history) : {df_long.shape}")
    print(f"Shape (2025–today)   : {df_2025.shape}")
    print(f"\nColumn dtypes:\n{df_long.dtypes.to_string()}")
    print(f"\nWeek range (full)    : {df_long['week'].min()} → {df_long['week'].max()}")
    print(f"Week range (2025+)   : {df_2025['week'].min()} → {df_2025['week'].max()}")
    print(f"Unique weeks (2025+) : {df_2025['week'].nunique()}")
    print(f"\nMean interest by term (2025–today):")
    print(df_2025.groupby("term")["interest"].mean().round(1).to_string())
    print(f"\nSample rows:\n{df_2025.head(9).to_string(index=False)}")


if __name__ == "__main__":
    main()
