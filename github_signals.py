"""
github_signals.py
-----------------
Fetch weekly star/fork additions for 5 AI SDK repos from 2025-01-01 to today.
Uses binary search on the paginated stargazers/forks endpoints to avoid
scanning the full star history for each repo.

Requires: GITHUB_TOKEN env var (5000 req/hr auth vs 60 req/hr unauth).
Output: data/github.csv
"""

import math
import os
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone

import pandas as pd
import requests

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
REPOS = [
    ("anthropics", "anthropic-sdk-python"),
    ("mistralai", "client-python"),
    ("openai", "openai-python"),
    ("google-gemini", "generative-ai-python"),
    ("meta-llama", "llama"),
]

PER_PAGE = 100
SLEEP_BETWEEN_PAGES = 0.25   # seconds — stay well inside rate limits
SLEEP_BETWEEN_REPOS = 1.0


# ---------------------------------------------------------------------------
# HTTP helpers
# ---------------------------------------------------------------------------

def _headers(star_accept: bool = False) -> dict:
    h: dict = {}
    if GITHUB_TOKEN:
        h["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    h["Accept"] = (
        "application/vnd.github.v3.star+json"
        if star_accept
        else "application/vnd.github.v3+json"
    )
    return h


def _get(url: str, params: dict | None = None, star_accept: bool = False) -> list | dict:
    for attempt in range(4):
        r = requests.get(url, headers=_headers(star_accept), params=params, timeout=30)
        if r.status_code == 403:
            reset_ts = int(r.headers.get("X-RateLimit-Reset", time.time() + 60))
            wait = max(reset_ts - time.time() + 5, 5)
            print(f"    Rate limited — sleeping {wait:.0f}s")
            time.sleep(wait)
            continue
        if r.status_code == 422:
            # GitHub returns 422 for pages beyond the allowed range
            return []
        r.raise_for_status()
        return r.json()
    raise RuntimeError(f"Failed after 4 attempts: {url}")


# ---------------------------------------------------------------------------
# Repo metadata
# ---------------------------------------------------------------------------

def repo_meta(owner: str, repo: str) -> tuple[int, int]:
    data = _get(f"https://api.github.com/repos/{owner}/{repo}")
    return data["stargazers_count"], data["forks_count"]


# ---------------------------------------------------------------------------
# Page-level date fetching
# ---------------------------------------------------------------------------

def _star_dates_on_page(owner: str, repo: str, page: int) -> list[datetime]:
    items = _get(
        f"https://api.github.com/repos/{owner}/{repo}/stargazers",
        params={"per_page": PER_PAGE, "page": page},
        star_accept=True,
    )
    if not isinstance(items, list):
        return []
    return [
        datetime.fromisoformat(i["starred_at"].replace("Z", "+00:00"))
        for i in items
        if "starred_at" in i
    ]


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

def _find_start_page(
    owner: str,
    repo: str,
    total: int,
    kind: str,   # "stars" | "forks"
) -> int:
    total_pages = max(1, math.ceil(total / PER_PAGE))
    fetch = _star_dates_on_page if kind == "stars" else _fork_dates_on_page

    lo, hi = 1, total_pages
    while lo < hi:
        mid = (lo + hi) // 2
        dates = fetch(owner, repo, mid)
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


def collect_weekly(
    owner: str,
    repo: str,
    total: int,
    kind: str,
) -> dict[tuple[int, int], int]:
    if total == 0:
        return {}

    fetch = _star_dates_on_page if kind == "stars" else _fork_dates_on_page
    total_pages = math.ceil(total / PER_PAGE)
    start_page = _find_start_page(owner, repo, total, kind)

    weekly: dict[tuple[int, int], int] = defaultdict(int)
    for page in range(start_page, total_pages + 1):
        dates = fetch(owner, repo, page)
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

    return dict(weekly)


# ---------------------------------------------------------------------------
# ISO week → Monday date string
# ---------------------------------------------------------------------------

def week_monday(year: int, week: int) -> str:
    return datetime.fromisocalendar(year, week, 1).strftime("%Y-%m-%d")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

rows = []

for owner, repo in REPOS:
    label = f"{owner}/{repo}"
    print(f"\n{label}")
    try:
        n_stars, n_forks = repo_meta(owner, repo)
        print(f"  total stars={n_stars:,}  total forks={n_forks:,}")

        print("  fetching weekly stars …")
        star_wk = collect_weekly(owner, repo, n_stars, "stars")
        print(f"    weeks with star activity since 2025: {len(star_wk)}")

        print("  fetching weekly forks …")
        fork_wk = collect_weekly(owner, repo, n_forks, "forks")
        print(f"    weeks with fork activity since 2025: {len(fork_wk)}")

        for yw in sorted(set(star_wk) | set(fork_wk)):
            rows.append({
                "week":        week_monday(*yw),
                "repo":        label,
                "stars_added": star_wk.get(yw, 0),
                "forks_added": fork_wk.get(yw, 0),
            })

    except Exception as exc:
        print(f"  SKIP ({exc})")

    time.sleep(SLEEP_BETWEEN_REPOS)

# ---------------------------------------------------------------------------
# Save
# ---------------------------------------------------------------------------

df = pd.DataFrame(rows)
out_path = os.path.join("data", "github.csv")
df.to_csv(out_path, index=False)

print(f"\n{'='*50}")
print(f"Saved → {out_path}")
print(f"Shape : {df.shape}")
print(f"\nColumn dtypes:\n{df.dtypes.to_string()}")
print(f"\nFirst 10 rows:\n{df.head(10).to_string()}")
print(f"\nTotal stars added per repo (2025–today):")
print(df.groupby("repo")["stars_added"].sum().sort_values(ascending=False).to_string())
print(f"\nWeek range: {df['week'].min()} → {df['week'].max()}")
print(f"Unique weeks: {df['week'].nunique()}")
