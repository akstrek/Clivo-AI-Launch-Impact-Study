"""
data_check.py
-------------
Validates all three signal CSVs before running causal analysis.
Checks: file presence, columns, required series, launch-window coverage,
no gaps larger than expected frequency, no negative sentinel values.
"""

import os
import sys
import pandas as pd

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")

# Launch dates (confirmed in project spec)
LAUNCH = {
    "claude_opus4": pd.Timestamp("2025-05-22"),   # DiD
    "gpt5":         pd.Timestamp("2025-08-07"),   # CausalImpact (monthly trends)
    "gemini3pro":   pd.Timestamp("2025-11-18"),   # Synthetic Control
}

passed = 0
failed = 0


def ok(msg):
    global passed
    passed += 1
    print(f"  [OK]   {msg}")


def fail(msg):
    global failed
    failed += 1
    print(f"  [FAIL] {msg}")


def section(title):
    print(f"\n{'─'*65}")
    print(f"  {title}")
    print(f"{'─'*65}")


def check_columns(df, required, label):
    for col in required:
        if col in df.columns:
            ok(f"column '{col}' present")
        else:
            fail(f"column '{col}' missing in {label}")


def check_series(values, required, label):
    for s in required:
        if s in values:
            ok(f"series '{s}' present")
        else:
            fail(f"series '{s}' missing — required for {label}")


def check_window(dates, launch, pre, post, unit, label):
    """Check that dates cover `pre` units before and `post` units after launch."""
    d = pd.to_datetime(dates)
    freq = pd.Timedelta(days=7) if unit == "weeks" else pd.DateOffset(months=1)
    need_pre  = launch - (pre  * freq if unit == "weeks" else pd.DateOffset(months=pre))
    need_post = launch + (post * freq if unit == "weeks" else pd.DateOffset(months=post))
    if d.min() <= need_pre:
        ok(f"{label}: {pre} {unit} pre-launch covered (earliest {d.min().date()})")
    else:
        fail(f"{label}: need pre-launch data from {need_pre.date()}, have {d.min().date()}")
    if d.max() >= need_post:
        ok(f"{label}: {post} {unit} post-launch covered (latest {d.max().date()})")
    else:
        fail(f"{label}: need post-launch data to {need_post.date()}, have {d.max().date()}")


def check_gaps(dates, max_gap_days, label):
    s = pd.to_datetime(dates).sort_values().reset_index(drop=True)
    gaps = s.diff().dropna()
    big = gaps[gaps > pd.Timedelta(days=max_gap_days)]
    if big.empty:
        ok(f"{label}: no gaps > {max_gap_days} days")
    else:
        fail(f"{label}: {len(big)} gap(s) > {max_gap_days}d detected")


def check_no_negatives(df, cols, label):
    total = sum((df[c] < 0).sum() for c in cols if c in df.columns)
    if total == 0:
        ok(f"{label}: no negative values in {cols}")
    else:
        fail(f"{label}: {total} negative value(s) in {cols}")


# ─── 1. github.csv ─────────────────────────────────────────────────────────────
section("1 / 3  github.csv  —  DiD (GitHub Stars)")

gh_path = os.path.join(DATA_DIR, "github.csv")
if not os.path.exists(gh_path):
    fail("github.csv not found")
    print("\nCannot continue — fix missing files first.\n")
    sys.exit(1)

gh = pd.read_csv(gh_path, parse_dates=["week"])
ok(f"loaded {len(gh):,} rows, {gh['repo'].nunique()} repos")
check_columns(gh, ["week", "repo", "stars_added", "forks_added"], "github.csv")
check_series(gh["repo"].unique(), [
    "anthropics/anthropic-sdk-python",
    "mistralai/client-python",
], "DiD")

for repo in ["anthropics/anthropic-sdk-python", "mistralai/client-python"]:
    sub = gh[gh["repo"] == repo]["week"]
    check_window(sub, LAUNCH["claude_opus4"], pre=12, post=12, unit="weeks", label=repo)
    check_gaps(sub, max_gap_days=10, label=repo)

check_no_negatives(gh, ["stars_added", "forks_added"], "github.csv")

print("\n  stars_added summary by repo:")
print(gh.groupby("repo")["stars_added"].describe(percentiles=[]).round(1)
        .drop(columns="count").to_string())


# ─── 2. trends.csv ─────────────────────────────────────────────────────────────
section("2 / 3  trends.csv  —  CausalImpact (Google Trends, monthly)")

tr_path = os.path.join(DATA_DIR, "trends.csv")
if not os.path.exists(tr_path):
    fail("trends.csv not found")
    sys.exit(1)

tr = pd.read_csv(tr_path, parse_dates=["week"])
ok(f"loaded {len(tr):,} rows, {tr['term'].nunique()} terms")
check_columns(tr, ["week", "term", "interest"], "trends.csv")
check_series(tr["term"].unique(), ["ChatGPT", "Claude AI", "Gemini AI"], "CausalImpact")

# Trends data is monthly; check 3 months pre/post (≈12 weeks)
for term in ["ChatGPT", "Claude AI", "Gemini AI"]:
    sub = tr[tr["term"] == term]["week"]
    check_window(sub, LAUNCH["gpt5"], pre=3, post=3, unit="months", label=term)
    check_gaps(sub, max_gap_days=35, label=term)

check_no_negatives(tr, ["interest"], "trends.csv")

print("\n  interest summary by term:")
print(tr.groupby("term")["interest"].describe(percentiles=[]).round(1)
        .drop(columns="count").to_string())


# ─── 3. hn.csv ─────────────────────────────────────────────────────────────────
section("3 / 3  hn.csv  —  Synthetic Control (HN Post Counts)")

hn_path = os.path.join(DATA_DIR, "hn.csv")
if not os.path.exists(hn_path):
    fail("hn.csv not found")
    sys.exit(1)

hn = pd.read_csv(hn_path, parse_dates=["week"])
ok(f"loaded {len(hn):,} rows, {hn['term'].nunique()} terms")
check_columns(hn, ["week", "term", "post_count"], "hn.csv")
check_series(hn["term"].unique(), [
    "Gemini", "Claude", "GPT-5", "Llama", "Mistral", "DeepSeek"
], "Synthetic Control")

for term in ["Gemini", "Claude", "GPT-5", "Llama", "Mistral", "DeepSeek"]:
    sub = hn[hn["term"] == term]["week"]
    check_window(sub, LAUNCH["gemini3pro"], pre=12, post=12, unit="weeks", label=term)
    check_gaps(sub, max_gap_days=10, label=term)

check_no_negatives(hn, ["post_count"], "hn.csv")

print("\n  post_count summary by term:")
print(hn.groupby("term")["post_count"].describe(percentiles=[]).round(1)
        .drop(columns="count").to_string())


# ─── Summary ────────────────────────────────────────────────────────────────────
section("Result")
total = passed + failed
print(f"  {passed}/{total} checks passed")
if failed == 0:
    print("  All checks passed — data is ready for causal analysis.\n")
else:
    print(f"  {failed} check(s) FAILED — fix before running models.\n")
    sys.exit(1)
