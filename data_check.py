"""
data_check.py
-------------
Validates all three signal CSVs before running causal analysis.
Checks: file presence, columns, required series, launch-window coverage,
no gaps larger than expected frequency, no negative sentinel values.

Multi-event switcher: each method (DiD / CausalImpact / SyntheticControl) now
runs against all 3 launches in config.LAUNCHES (9 combos total), using each
method's per-launch treated series (config.EVENT_REPOS / CI_TREATED_BY_LAUNCH
/ SC_TREATED_BY_LAUNCH) and that launch's own date as the event window anchor.
"""

import os
import sys
import pandas as pd

# Windows consoles default to a codepage (e.g. cp1252) that can't encode the
# box-drawing/en-dash characters below, crashing on the first section header.
# Force UTF-8 stdout regardless of the host console.
sys.stdout.reconfigure(encoding="utf-8")

import config

DATA_DIR = str(config.DATA_DIR)

# Launch dates for all 3 events (single source of truth: config.LAUNCHES).
# Each method now runs against every launch in this dict (9 combos total).
LAUNCH_DATES = {slug: pd.Timestamp(info["date"]) for slug, info in config.LAUNCHES.items()}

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
section("1 / 4  github.csv  —  DiD (GitHub Forks)  —  3 launches")

gh_path = os.path.join(DATA_DIR, "github.csv")
if not os.path.exists(gh_path):
    fail("github.csv not found")
    print("\nCannot continue — fix missing files first.\n")
    sys.exit(1)

gh = pd.read_csv(gh_path, parse_dates=["week"])
ok(f"loaded {len(gh):,} rows, {gh['repo'].nunique()} repos")
check_columns(gh, ["week", "repo", "forks_added"], "github.csv")

# Required series = every launch's treated repo (config.EVENT_REPOS) plus the
# fixed control repo used for all 3 launches.
did_required_repos = sorted(set(config.EVENT_REPOS.values()) | {config.DID_CONTROL_REPO})
check_series(gh["repo"].unique(), did_required_repos, "DiD")

for launch_slug, launch_date in LAUNCH_DATES.items():
    treated_repo = config.EVENT_REPOS[launch_slug]
    print(f"\n  -- {launch_slug} (treated={treated_repo}, control={config.DID_CONTROL_REPO}) --")
    for repo in [treated_repo, config.DID_CONTROL_REPO]:
        sub = gh[gh["repo"] == repo]["week"]
        check_window(sub, launch_date, pre=12, post=12, unit="weeks", label=f"{launch_slug}/{repo}")
        check_gaps(sub, max_gap_days=10, label=f"{launch_slug}/{repo}")

check_no_negatives(gh, ["forks_added"], "github.csv")

print("\n  forks_added summary by repo:")
print(gh.groupby("repo")["forks_added"].describe(percentiles=[]).round(1)
        .drop(columns="count").to_string())


# ─── 2. trends.csv ─────────────────────────────────────────────────────────────
section("2 / 4  trends.csv  —  CausalImpact (Google Trends, monthly)  —  3 launches")

tr_path = os.path.join(DATA_DIR, "trends.csv")
if not os.path.exists(tr_path):
    fail("trends.csv not found")
    sys.exit(1)

tr = pd.read_csv(tr_path, parse_dates=["week"])
ok(f"loaded {len(tr):,} rows, {tr['term'].nunique()} terms")
check_columns(tr, ["week", "term", "interest"], "trends.csv")

ci_terms = sorted(config.CI_TREATED_BY_LAUNCH.values())  # {ChatGPT, Claude AI, Gemini AI}
check_series(tr["term"].unique(), ci_terms, "CausalImpact")

# Trends data is monthly; check 3 months pre/post (≈12 weeks) for the treated
# term + its covariates (the other 2 terms), evaluated against EACH launch's
# own date -- covariates share the same pre/post window as the treated series.
for launch_slug, launch_date in LAUNCH_DATES.items():
    treated_term = config.CI_TREATED_BY_LAUNCH[launch_slug]
    print(f"\n  -- {launch_slug} (treated={treated_term}) --")
    for term in ci_terms:
        sub = tr[tr["term"] == term]["week"]
        check_window(sub, launch_date, pre=3, post=3, unit="months", label=f"{launch_slug}/{term}")
        check_gaps(sub, max_gap_days=35, label=f"{launch_slug}/{term}")

check_no_negatives(tr, ["interest"], "trends.csv")

print("\n  interest summary by term:")
print(tr.groupby("term")["interest"].describe(percentiles=[]).round(1)
        .drop(columns="count").to_string())


# ─── 3. hn.csv ─────────────────────────────────────────────────────────────────
section("3 / 4  hn.csv  —  Synthetic Control (HN Post Counts)  —  3 launches")

hn_path = os.path.join(DATA_DIR, "hn.csv")
if not os.path.exists(hn_path):
    fail("hn.csv not found")
    sys.exit(1)

hn = pd.read_csv(hn_path, parse_dates=["week"])
ok(f"loaded {len(hn):,} rows, {hn['term'].nunique()} terms")
check_columns(hn, ["week", "term", "post_count"], "hn.csv")

# Required series = every launch's treated term plus every launch's donor pool.
sc_required_terms = sorted(
    set(config.SC_TREATED_BY_LAUNCH.values())
    | {donor for pool in config.SC_DONOR_POOLS.values() for donor in pool}
)
check_series(hn["term"].unique(), sc_required_terms, "Synthetic Control")

for launch_slug, launch_date in LAUNCH_DATES.items():
    treated_term = config.SC_TREATED_BY_LAUNCH[launch_slug]
    donor_pool   = config.SC_DONOR_POOLS[launch_slug]
    print(f"\n  -- {launch_slug} (treated={treated_term}, donors={donor_pool}) --")
    for term in [treated_term] + donor_pool:
        sub = hn[hn["term"] == term]["week"]
        check_window(sub, launch_date, pre=12, post=12, unit="weeks", label=f"{launch_slug}/{term}")
        check_gaps(sub, max_gap_days=10, label=f"{launch_slug}/{term}")

check_no_negatives(hn, ["post_count"], "hn.csv")

print("\n  post_count summary by term:")
print(hn.groupby("term")["post_count"].describe(percentiles=[]).round(1)
        .drop(columns="count").to_string())


# ─── 4. events.json registry stubs ─────────────────────────────────────────────
section("4 / 4  events.json  —  registry stubs (no series data yet)")

# config.LAUNCHES (used for every check above) is derived from events.json but
# intentionally excludes any registry entry without a `series` block -- so the
# 3 checks above never touch the 7 name+date-only stub launches (Phase 2
# backfill list) and can't error on their missing data. Confirm that
# explicitly here: every registry entry with a `date` but no `series` is a
# stub, contributes nothing to any of the 3 CSVs' required-series checks
# above, and is exactly accounted for (not silently dropped, not silently
# promoted into LAUNCHES).
stub_events = {slug: e for slug, e in config.EVENTS.items() if "date" in e and "series" not in e}
if len(stub_events) == 0:
    fail("expected at least one name+date-only stub launch in events.json, found none")
else:
    ok(f"{len(stub_events)} stub launch(es) found in events.json, correctly excluded from config.LAUNCHES: "
       f"{sorted(stub_events)}")

for slug in stub_events:
    if slug in config.LAUNCHES:
        fail(f"events.json stub '{slug}' has no series but was still promoted into config.LAUNCHES")
    else:
        ok(f"'{slug}': not in config.LAUNCHES (no series data yet) — correctly skipped by checks 1-3 above")

evergreen_events = {slug: e for slug, e in config.EVENTS.items() if "date" not in e}
ok(f"{len(evergreen_events)} evergreen (no-date) registry product(s): {sorted(evergreen_events)}")


# ─── Summary ────────────────────────────────────────────────────────────────────
section("Result")
total = passed + failed
print(f"  {passed}/{total} checks passed")
if failed == 0:
    print("  All checks passed — data is ready for causal analysis.\n")
else:
    print(f"  {failed} check(s) FAILED — fix before running models.\n")
    sys.exit(1)
