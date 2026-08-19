"""
scripts/build_static_api.py
----------------------------
Pre-renders the public, read-only routes of api/main.py into static JSON
files under public/data-api/, so the deployed site can be served entirely
by Vercel's static file layer -- no live Python server required.

Railway's free trial expired and the project is not moving to a paid plan,
so api/main.py can no longer be assumed to be running in production. Every
route it serves is a pure function of files already committed to the repo
(data/*.json, data/*.csv, events.json via config.py), so there is nothing
for a live server to compute that this script cannot compute once, ahead of
time, at commit time.

Mirrors (not imports) api/main.py's route handlers, using the same config.py
data so the two can never disagree on what a launch/product/event means.
Routes intentionally NOT mirrored:
  /api/health  -- meaningless once there is no live process to report on
  /api/plots   -- confirmed unused by the frontend
  /api/query   -- LightRAG, confirmed unused by the frontend, already 503s
                  in every deployed environment today

Run after any change to data/*.json, data/*.csv, or events.json:
  python scripts/build_static_api.py
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config  # noqa: E402

OUT_DIR = config.BASE_DIR / "public" / "data-api"

RESULT_FILE_PREFIXES = {
    "did": "did_results",
    "causal-impact": "causal_impact_results",
    "synthetic-control": "synthetic_control_results",
}
EVENT_METHOD_SOURCE = {
    "did": "github",
    "causal-impact": "trends",
    "synthetic-control": "hn",
}
SIGNAL_SOURCES = {
    "github": {"file": "github.csv", "term_col": "repo", "date_col": "week", "value_cols": ["forks_added"], "freq": "weekly"},
    "trends": {"file": "trends.csv", "term_col": "term", "date_col": "week", "value_cols": ["interest"], "freq": "monthly"},
    "hn": {"file": "hn.csv", "term_col": "term", "date_col": "week", "value_cols": ["post_count"], "freq": "weekly"},
}
SUMMARY_DEFAULT_LAUNCH = {
    "did": "claude-opus-4",
    "causal-impact": "gpt-5",
    "synthetic-control": "gemini-3-pro",
}

def _current_products() -> dict[str, tuple[str, str, str | None]]:
    # Recomputed on every call (not a module-level constant) so a caller that
    # imports this module once and calls build_signals() repeatedly across
    # multiple config.reload_events() cycles (Launchpad's publish/override
    # flow) always sees the live registry, not whatever it looked like the
    # first time this module happened to be imported.
    return {
        slug: (source, term, config.launch_date(launch_slug))
        for slug, (source, term, launch_slug) in config.PRODUCTS.items()
    }


def _write(rel_path: str, payload) -> None:
    path = OUT_DIR / rel_path
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, default=str)
    print(f"  wrote {path.relative_to(config.BASE_DIR)}")


def _event_label(week: pd.Timestamp, launch_date: str | None, freq: str = "weekly") -> str | None:
    if launch_date is None:
        return None
    ld = pd.Timestamp(launch_date)

    if freq == "monthly":
        if week.year == ld.year and week.month == ld.month:
            return "launch_month"
        diff_months = (week.year - ld.year) * 12 + (week.month - ld.month)
        if -4 <= diff_months < 0:
            return f"pre_launch_{abs(diff_months)}m"
        if 1 <= diff_months <= 9:
            return f"post_launch_{diff_months}m"
        return None

    diff = (week - ld).days
    if 0 <= diff < 7:
        return "launch_week"
    if -28 <= diff < 0:
        return f"pre_launch_{abs(diff) // 7 + 1}w"
    if 0 < diff <= 84:
        return f"post_launch_{diff // 7 + 1}w"
    return None


def build_results() -> None:
    print("Building /results ...")
    for method, prefix in RESULT_FILE_PREFIXES.items():
        for launch in config.LAUNCHES:
            path = config.DATA_DIR / f"{prefix}_{launch}.json"
            if not path.exists():
                continue
            with open(path, encoding="utf-8") as f:
                payload = json.load(f)
            _write(f"results/{method}/{launch}.json", payload)


def build_signals() -> None:
    print("Building /signals ...")
    for product, (source, term, launch_date) in _current_products().items():
        src = SIGNAL_SOURCES[source]
        csv_path = config.DATA_DIR / src["file"]
        if not csv_path.exists():
            continue
        df = pd.read_csv(csv_path, parse_dates=[src["date_col"]])
        df = df[df[src["term_col"]] == term].sort_values(src["date_col"])
        if df.empty:
            continue

        freq = src.get("freq", "weekly")
        rows = []
        for _, row in df.iterrows():
            week = row[src["date_col"]]
            entry: dict = {"week": str(week.date())}
            for col in src["value_cols"]:
                val = row[col]
                entry[col] = int(val) if str(val) == str(int(val)) else float(val)
            entry["event"] = _event_label(week, launch_date, freq)
            rows.append(entry)

        payload = {
            "product": product,
            "signal": source,
            "term": term,
            "launch_date": launch_date,
            "series": rows,
        }
        _write(f"signals/{product}/{source}.json", payload)


def build_events() -> None:
    print("Building /events ...")
    events = []
    for slug, entry in config.EVENTS.items():
        if "date" not in entry:
            continue
        series = entry.get("series") or {}
        availability = {}
        for method, source in EVENT_METHOD_SOURCE.items():
            has_series = source in series
            result_path = config.DATA_DIR / f"{RESULT_FILE_PREFIXES[method]}_{slug}.json"
            availability[method] = bool(has_series and result_path.exists())
        events.append({
            "slug": slug,
            "name": entry["name"],
            "date": entry["date"],
            "availability": availability,
        })
    events.sort(key=lambda e: e["date"])
    _write("events.json", {"n_events": len(events), "events": events})


def _load_json(filename: str):
    path = config.DATA_DIR / filename
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def build_summary() -> None:
    print("Building /summary ...")
    entries = []

    did = _load_json(f"did_results_{SUMMARY_DEFAULT_LAUNCH['did']}.json")
    if did:
        entries.append({
            "launch": config.LAUNCHES["claude-opus-4"]["name"],
            "launch_date": did["launch_date"],
            "method": "DiD",
            "signal": "GitHub Forks",
            "metric": "forks_added/week",
            "lift": did["did_estimate"],
            "ci_95": did["ci_95"],
            "p_value": did["p_value"],
            "significant": did["significant"],
            "durable": did["durable_lift"]["durable"],
        })

    ci = _load_json(f"causal_impact_results_{SUMMARY_DEFAULT_LAUNCH['causal-impact']}.json")
    if ci:
        entries.append({
            "launch": config.LAUNCHES["gpt-5"]["name"],
            "launch_date": ci["launch_date"],
            "method": "CausalImpact (First-Diff OLS)",
            "signal": "Google Trends interest",
            "metric": "index points (0-100)",
            "lift": ci["mean_effect"],
            "ci_95": ci["ci_95"],
            "p_value": None,
            "significant": ci["significant"],
            "durable": ci["durable"],
            "model_quality_pass": ci["model_quality"]["r2_pass"],
        })

    sc = _load_json(f"synthetic_control_results_{SUMMARY_DEFAULT_LAUNCH['synthetic-control']}.json")
    if sc:
        entries.append({
            "launch": config.LAUNCHES["gemini-3-pro"]["name"],
            "launch_date": sc["launch_date"],
            "method": "Synthetic Control",
            "signal": "HN Posts",
            "metric": "posts/week",
            "lift": sc["mean_post_gap"],
            "ci_95": None,
            "p_value": sc["permutation_p"],
            "significant": sc.get("verdict") == "durable",
            "durable": sc["durable"],
            "verdict": sc.get("verdict"),
            "mspe_pass": sc.get("mspe_pass"),
        })

    entries.sort(key=lambda e: abs(e["lift"]), reverse=True)
    for i, e in enumerate(entries, start=1):
        e["rank_by_lift"] = i

    durable_entries = [e for e in entries if e["durable"]]
    nondurable_entries = [e for e in entries if not e["durable"]]
    for i, e in enumerate(durable_entries + nondurable_entries, start=1):
        e["rank_by_durability"] = i

    _write("summary.json", {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "n_launches": len(entries),
        "launches": entries,
    })


if __name__ == "__main__":
    build_results()
    build_signals()
    build_events()
    build_summary()
    print(f"\nStatic API build complete -> {OUT_DIR.relative_to(config.BASE_DIR)}")
