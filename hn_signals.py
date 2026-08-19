"""
hn_signals.py
-------------
Fetch weekly Hacker News story counts per AI product term via the
Algolia HN Search API (https://hn.algolia.com/api/v1).

Terms chosen to support the Synthetic Control analysis:
  Treatment  : "Gemini"    (Gemini 3 Pro launch Nov 18 2025)
  Donor pool : "Claude", "GPT-5", "Llama", "Mistral", "DeepSeek"

Each (term, week) pair is a single API call with hitsPerPage=0 — only
nbHits is read, so the response is tiny and fast.

No auth required. Rate limit: ~10k req/hr sustained; 0.1s sleep is safe.

Output: data/hn.csv
Columns: week (YYYY-MM-DD Monday), term, post_count
"""

import os
import time
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests

import config

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

# Derived from events.json (registry-driven, Phase 2): every launch's own
# `hn` series term plus every evergreen (no-date) hn-source product, union'd
# across the whole registry. Content-equivalent to the old hardcoded
# ["Gemini", "Claude", "GPT-5", "Llama", "Mistral", "DeepSeek"] (verified via
# a sorted-set dry-run check).
TERMS = config.hn_terms()

START_DATE = datetime(2025, 1, 6, tzinfo=timezone.utc)   # first Monday of 2025
# Defaults to today so a plain re-run always pulls the latest available week;
# override via CLIVO_END_DATE (YYYY-MM-DD) to pin a specific end date instead
# (e.g. to reproduce a past run exactly).
END_DATE = datetime.strptime(
    os.environ.get("CLIVO_END_DATE", datetime.now(timezone.utc).strftime("%Y-%m-%d")),
    "%Y-%m-%d",
).replace(tzinfo=timezone.utc)

SLEEP_BETWEEN_CALLS = 0.12   # seconds
MAX_RETRIES = 4
RETRY_SLEEP = 10

API_BASE = "https://hn.algolia.com/api/v1/search_by_date"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def mondays_between(start: datetime, end: datetime) -> list[datetime]:
    """Return list of Monday datetimes from start up to (not including) end."""
    weeks = []
    current = start
    while current < end:
        weeks.append(current)
        current += timedelta(weeks=1)
    return weeks


def fetch_count(term: str, week_start: datetime, week_end: datetime) -> int:
    params = {
        "query":         term,
        "tags":          "story",
        "numericFilters": (
            f"created_at_i>{int(week_start.timestamp())},"
            f"created_at_i<{int(week_end.timestamp())}"
        ),
        "hitsPerPage": 0,
    }
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            r = requests.get(API_BASE, params=params, timeout=20)
            r.raise_for_status()
            return r.json().get("nbHits", 0)
        except Exception as exc:
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_SLEEP)
            else:
                print(f"    WARN: failed for '{term}' week {week_start.date()} — {exc}")
                return -1   # sentinel so missing weeks are visible in data_check


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    weeks = mondays_between(START_DATE, END_DATE)
    print(f"Terms  : {TERMS}")
    print(f"Weeks  : {len(weeks)}  ({weeks[0].date()} → {weeks[-1].date()})")
    print(f"Total API calls: {len(TERMS) * len(weeks)}\n")

    rows = []
    for term in TERMS:
        print(f"Fetching '{term}' …", end=" ", flush=True)
        for week_start in weeks:
            week_end = week_start + timedelta(weeks=1)
            count = fetch_count(term, week_start, week_end)
            rows.append({
                "week":       week_start.strftime("%Y-%m-%d"),
                "term":       term,
                "post_count": count,
            })
            time.sleep(SLEEP_BETWEEN_CALLS)
        print("done")

    # -----------------------------------------------------------------------
    # Save
    # -----------------------------------------------------------------------

    df = pd.DataFrame(rows)
    out_path = config.DATA_DIR / "hn.csv"
    df.to_csv(out_path, index=False)

    df_clean = df[df["post_count"] >= 0]   # exclude -1 sentinels for summary stats
    missing = (df["post_count"] == -1).sum()

    print(f"\nSaved → {out_path}")
    print(f"Shape         : {df.shape}")
    print(f"Missing weeks : {missing}")
    print(f"\nColumn dtypes:\n{df.dtypes.to_string()}")
    print(f"\nWeek range    : {df['week'].min()} → {df['week'].max()}")
    print(f"Unique weeks  : {df['week'].nunique()}")
    print(f"\nMean weekly post count by term:")
    print(df_clean.groupby("term")["post_count"].mean().round(1).sort_values(ascending=False).to_string())
    print(f"\nTotal posts counted by term:")
    print(df_clean.groupby("term")["post_count"].sum().sort_values(ascending=False).to_string())
    print(f"\nSample rows:\n{df.head(12).to_string(index=False)}")


if __name__ == "__main__":
    main()
