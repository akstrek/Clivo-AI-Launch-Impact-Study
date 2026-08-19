"""
github_signals.py
-----------------
Fetch weekly fork additions for 5 AI SDK repos from 2025-01-01 to today.
Uses binary search on the paginated forks endpoint to avoid scanning the
full fork history for each repo.

Star tracking was dropped: as of 2026-06-30 GitHub restricts
GET /repos/{owner}/{repo}/stargazers to repo admins/collaborators only --
every other authenticated request now 404s, for every repo, regardless of
token scopes (verified directly against torvalds/linux). See
https://github.blog/changelog/2026-06-30-upcoming-access-restrictions-to-public-api-endpoints-and-ui-views/
This is not fixable client-side; data/github.csv no longer has a
`stars_added` column as of this change.

Requires: GITHUB_TOKEN env var (5000 req/hr auth vs 60 req/hr unauth).
Output: data/github.csv
"""

import math
import os
import sys
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests

import config

# Windows consoles default to a codepage (e.g. cp1252) that can't encode the
# en-dash/arrow characters in this script's status messages, crashing on
# save. Force UTF-8 stdout regardless of the host console.
sys.stdout.reconfigure(encoding="utf-8")

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
if not GITHUB_TOKEN:
    print("WARNING: GITHUB_TOKEN not set — unauthenticated rate limit is 60 req/hr.")
    print("Set it with:  export GITHUB_TOKEN=<your_pat>")

START_DATE = datetime(2025, 1, 1, tzinfo=timezone.utc)
TODAY = datetime.now(timezone.utc)

# Repos chosen to support all three causal analyses:
#   DiD treatment  : anthropics/anthropic-sdk-python  (Claude Opus 4)
#   DiD control    : mistralai/client-python           (Mistral — no event in window)
#   CausalImpact   : openai/openai-python              (GPT-5 reference)
#   Synthetic ctrl : google-gemini/generative-ai-python (Gemini 3 Pro reference)
#   Donor pool     : meta-llama/llama                  (Llama reference)
#
# NOTE: only anthropic-sdk-python and mistralai/client-python actually feed
# did.py today (github.csv is DiD's only input). openai-python,
# generative-ai-python and llama are collected for future GitHub-signal use
# by CausalImpact/Synthetic Control (currently Trends- and HN-based) and for
# LightRAG corpus provenance -- kept here intentionally, not dead code.
#
# Derived from events.json (registry-driven, Phase 2): every launch's own
# `github` series repo, every evergreen (no-date) github-source product
# (mistralai/client-python), plus config.py's explicit
# _FUTURE_GITHUB_REPOS list (meta-llama/llama -- deliberately NOT modeled as
# a registry product, see config.py's github_repos() comment, so DiD control
# auto-selection doesn't treat it as a second candidate control). Content-
# equivalent to the old hardcoded 5-tuple list (verified via a sorted-set
# dry-run check).
REPOS = [tuple(r.split("/", 1)) for r in config.github_repos()]

PER_PAGE = 100
SLEEP_BETWEEN_PAGES = 0.25   # seconds — stay well inside rate limits
SLEEP_BETWEEN_REPOS = 1.0


# ---------------------------------------------------------------------------
# HTTP helpers
# ---------------------------------------------------------------------------

def _headers() -> dict:
    h: dict = {}
    if GITHUB_TOKEN:
        h["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    h["Accept"] = "application/vnd.github.v3+json"
    return h


def _get(url: str, params: dict | None = None) -> list | dict:
    for attempt in range(4):
        r = requests.get(url, headers=_headers(), params=params, timeout=30)
        if r.status_code == 403:
            reset_ts = int(r.headers.get("X-RateLimit-Reset", time.time() + 60))
            wait = max(reset_ts - time.time() + 5, 5)
            print(f"    Rate limited — sleeping {wait:.0f}s")
            time.sleep(wait)
            continue
        if r.status_code in (404, 422):
            # GitHub returns 422 (documented) or 404 (observed in practice for
            # large repos) for forks pages beyond the depth it will paginate
            # to. Safe to treat as "no more data": _get() is only ever called
            # mid-pagination for a repo whose existence repo_meta() already
            # confirmed earlier in the same loop iteration, so a 404 here
            # can't mean "repo not found".
            return []
        r.raise_for_status()
        return r.json()
    raise RuntimeError(f"Failed after 4 attempts: {url}")


# ---------------------------------------------------------------------------
# Repo metadata
# ---------------------------------------------------------------------------

def repo_meta(owner: str, repo: str) -> int:
    data = _get(f"https://api.github.com/repos/{owner}/{repo}")
    return data["forks_count"]


# ---------------------------------------------------------------------------
# Page-level date fetching
# ---------------------------------------------------------------------------

def _fork_dates_on_page(owner: str, repo: str, page: int) -> list[datetime]:
    items = _get(
        f"https://api.github.com/repos/{owner}/{repo}/forks",
        params={"per_page": PER_PAGE, "page": page, "sort": "oldest"},
    )
    if not isinstance(items, list):
        return []
    return [
        datetime.fromisoformat(i["created_at"].replace("Z", "+00:00"))
        for i in items
        if "created_at" in i
    ]


# ---------------------------------------------------------------------------
# Binary search: find lowest page whose last date >= START_DATE
# ---------------------------------------------------------------------------

def _find_start_page(owner: str, repo: str, total: int) -> int:
    total_pages = max(1, math.ceil(total / PER_PAGE))

    lo, hi = 1, total_pages
    while lo < hi:
        mid = (lo + hi) // 2
        dates = _fork_dates_on_page(owner, repo, mid)
        time.sleep(SLEEP_BETWEEN_PAGES)
        if not dates:
            hi = mid
            continue
        if dates[-1] < START_DATE:
            lo = mid + 1
        else:
            hi = mid

    # Back off one page so we don't miss items straddling the boundary
    return max(1, lo - 1)


# ---------------------------------------------------------------------------
# Collect weekly additions
# ---------------------------------------------------------------------------

def _to_iso_week(dt: datetime) -> tuple[int, int]:
    cal = dt.isocalendar()
    return cal[0], cal[1]   # (year, week_number)


def _all_weeks_in_range(start: datetime, end: datetime) -> list[tuple[int, int]]:
    """ISO (year, week) tuples for every Monday from start up to end, inclusive."""
    weeks = []
    current = start
    while current <= end:
        weeks.append(_to_iso_week(current))
        current += timedelta(weeks=1)
    return weeks


def collect_weekly(owner: str, repo: str, total: int) -> dict[tuple[int, int], int]:
    weekly: dict[tuple[int, int], int] = defaultdict(int)

    if total > 0:
        total_pages = math.ceil(total / PER_PAGE)
        start_page = _find_start_page(owner, repo, total)

        for page in range(start_page, total_pages + 1):
            dates = _fork_dates_on_page(owner, repo, page)
            if not dates:
                break
            past_end = False
            for dt in dates:
                if dt < START_DATE:
                    continue
                if dt > TODAY:
                    past_end = True
                    break
                weekly[_to_iso_week(dt)] += 1
            if past_end:
                break
            time.sleep(SLEEP_BETWEEN_PAGES)

    # Emit an explicit 0 row for every week in the tracked window that had no
    # fork activity -- otherwise sparse weeks are silently absent from the
    # CSV, which data_check.py's gap detector then flags as missing data.
    for yw in _all_weeks_in_range(START_DATE, TODAY):
        weekly.setdefault(yw, 0)

    return dict(weekly)


# ---------------------------------------------------------------------------
# ISO week → Monday date string
# ---------------------------------------------------------------------------

def week_monday(year: int, week: int) -> str:
    return datetime.fromisocalendar(year, week, 1).strftime("%Y-%m-%d")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    rows = []

    for owner, repo in REPOS:
        label = f"{owner}/{repo}"
        print(f"\n{label}")
        try:
            n_forks = repo_meta(owner, repo)
            print(f"  total forks={n_forks:,}")

            print("  fetching weekly forks …")
            fork_wk = collect_weekly(owner, repo, n_forks)
            n_active = sum(1 for v in fork_wk.values() if v > 0)
            print(f"    {len(fork_wk)} weeks covered, {n_active} with fork activity")

            for yw in sorted(fork_wk):
                rows.append({
                    "week":        week_monday(*yw),
                    "repo":        label,
                    "forks_added": fork_wk[yw],
                })

        except Exception as exc:
            print(f"  SKIP ({exc})")

        time.sleep(SLEEP_BETWEEN_REPOS)

    # -----------------------------------------------------------------------
    # Save
    # -----------------------------------------------------------------------

    df = pd.DataFrame(rows)
    out_path = config.DATA_DIR / "github.csv"
    df.to_csv(out_path, index=False)

    print(f"\n{'='*50}")
    print(f"Saved → {out_path}")
    print(f"Shape : {df.shape}")
    print(f"\nColumn dtypes:\n{df.dtypes.to_string()}")
    print(f"\nFirst 10 rows:\n{df.head(10).to_string()}")
    print(f"\nTotal forks added per repo (2025–today):")
    print(df.groupby("repo")["forks_added"].sum().sort_values(ascending=False).to_string())
    print(f"\nWeek range: {df['week'].min()} → {df['week'].max()}")
    print(f"Unique weeks: {df['week'].nunique()}")


if __name__ == "__main__":
    main()
