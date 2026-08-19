"""
config.py
---------
Single source of truth for launch events, series terms, donor pools, and
data paths. Imported by every Python consumer in this repo (analysis
scripts, api/main.py, data_check.py, lightrag_ingest.py, collectors,
scripts/check_supabase.py) so a launch date or path never has to be edited
in more than one place.

NOT imported by modal_corpus.py -- that file is deployed standalone to a
remote Modal container via `modal deploy`, and importing local config.py
there requires `Image.add_local_python_source("config")` plus a redeploy.
See the comment above FILTER_KEYWORDS in modal_corpus.py.

--- events.json (Phase 2: config-driven event registry) --------------------
LAUNCHES / PRODUCTS and everything derived from them below used to be Python
dict literals hand-edited in this file. They are now DERIVED at import time
from events.json (repo root), a small registry of launch events (some with
full github/trends/hn series + precomputed results, some are name+date-only
stubs awaiting a future data backfill) plus a handful of "evergreen" (no
`date`) products used as donor/covariate/control candidates. Adding a new
launch is now a data change (append to events.json), not a code change --
see clivo_revision_plan.md's Phase 2 section for the full design.

`_load_events()` validates events.json at import time and fails fast (raises
ValueError) on a malformed entry, so a broken registry edit is caught
immediately rather than silently mid-precompute.

Everything this module exposed BEFORE events.json existed (LAUNCHES,
PRODUCTS, EVENT_REPOS, CI_TREATED_BY_LAUNCH, SC_TREATED_BY_LAUNCH,
SC_DONOR_POOLS, DID_CONTROL_REPO, DID_TREATED_REPO, CI_TREATED, CI_COVARIATES,
SC_DONORS) still exists with the exact same shape and values -- did.py,
synthetic_control.py, causal_impact.py, api/main.py and data_check.py did
not need any code changes for this migration.

IMPORTANT: `LAUNCHES` intentionally contains only the 3 real launches that
have full series data (claude-opus-4, gpt-5, gemini-3-pro) -- NOT the 7
name+date-only stubs in events.json. This preserves every existing
consumer's assumption that `config.LAUNCHES` means "a launch with real,
precomputed results" (tests/test_results_schema.py and
tests/test_modal_config_consistency.py both depend on this). The full
10-launch (3 real + 7 stub) registry is exposed separately as `EVENTS`
(all 14 registry entries, including the 4 evergreen non-launch products) and
consumed by `GET /api/events` in api/main.py.
"""
import json
import os
from datetime import date
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

import event_selection
from donor_audit import audit_donor_contamination  # noqa: F401 -- re-exported for convenience

load_dotenv(Path(__file__).resolve().parent / ".env", override=False)

BASE_DIR  = Path(__file__).resolve().parent
DATA_DIR  = BASE_DIR / "data"
PLOTS_DIR = BASE_DIR / "plots"

# Sibling corpus repo; override with CLIVO_CORPUS_DIR.
#
# As of this writing, NEITHER of the two paths previously hardcoded in this
# repo actually exists on this machine:
#   - api/main.py used the SPACE-named sibling:     ../AI Projects/lightrag-corpus
#   - lightrag_ingest.py / check_supabase.py used:  ../AI_Projects/lightrag-corpus (underscore)
# `ls` against both returned "No such file or directory" -- so /api/query has
# been returning 503 locally regardless of which naming convention was in
# play. The default below keeps the underscore convention (2 of the 3 prior
# references used it) for continuity; set CLIVO_CORPUS_DIR to wherever your
# checkout of the lightrag-corpus repo actually lives.
CORPUS_DIR = Path(os.environ.get(
    "CLIVO_CORPUS_DIR",
    # BASE_DIR.parent is ".../Documents/AI Projects" (this repo's immediate
    # parent); BASE_DIR.parent.parent is ".../Documents", the shared parent
    # of both the "AI Projects" (space) and "AI_Projects" (underscore) trees
    # -- "AI_Projects" is a SIBLING of "AI Projects", not nested inside it.
    BASE_DIR.parent.parent / "AI_Projects" / "lightrag-corpus",
))

# ---------------------------------------------------------------------------
# events.json: load + validate
# ---------------------------------------------------------------------------

EVENTS_PATH = BASE_DIR / "events.json"

_ALLOWED_TOP_KEYS    = {"name", "date", "series", "overrides"}
_ALLOWED_SERIES_KEYS = {"github", "trends", "hn"}
_SERIES_FIELD        = {"github": "repo", "trends": "term", "hn": "term"}


def _validate_series_block(slug: str, series) -> None:
    if not isinstance(series, dict):
        raise ValueError(f"events.json['{slug}'].series must be an object")
    unknown = set(series) - _ALLOWED_SERIES_KEYS
    if unknown:
        raise ValueError(f"events.json['{slug}'].series has unknown source(s) {unknown}")
    for source, block in series.items():
        field = _SERIES_FIELD[source]
        if not isinstance(block, dict) or not isinstance(block.get(field), str) or not block[field].strip():
            raise ValueError(
                f"events.json['{slug}'].series.{source} must be an object with a non-empty '{field}'"
            )


def _validate_overrides_block(slug: str, overrides) -> None:
    if not isinstance(overrides, dict):
        raise ValueError(f"events.json['{slug}'].overrides must be an object")
    sc = overrides.get("synthetic_control")
    if sc is not None:
        if not isinstance(sc, dict) or (
            "donors" in sc and (
                not isinstance(sc["donors"], list) or not all(isinstance(d, str) for d in sc["donors"])
            )
        ):
            raise ValueError(f"events.json['{slug}'].overrides.synthetic_control.donors must be a list of strings")
    ci = overrides.get("causal_impact")
    if ci is not None:
        if not isinstance(ci, dict) or (
            "covariates" in ci and (
                not isinstance(ci["covariates"], list) or not all(isinstance(c, str) for c in ci["covariates"])
            )
        ):
            raise ValueError(f"events.json['{slug}'].overrides.causal_impact.covariates must be a list of strings")
    did_ov = overrides.get("did")
    if did_ov is not None:
        if not isinstance(did_ov, dict) or ("control" in did_ov and not isinstance(did_ov["control"], str)):
            raise ValueError(f"events.json['{slug}'].overrides.did.control must be a string")


def _validate_event(slug: str, entry) -> None:
    if not isinstance(entry, dict):
        raise ValueError(f"events.json['{slug}'] must be an object")
    if not isinstance(entry.get("name"), str) or not entry["name"].strip():
        raise ValueError(f"events.json['{slug}'] missing/invalid 'name'")
    unknown_top = set(entry) - _ALLOWED_TOP_KEYS
    if unknown_top:
        raise ValueError(f"events.json['{slug}'] has unknown key(s) {unknown_top}")
    if "date" in entry:
        try:
            date.fromisoformat(entry["date"])
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"events.json['{slug}'].date {entry.get('date')!r} is not a valid YYYY-MM-DD date"
            ) from exc
    if "series" in entry:
        _validate_series_block(slug, entry["series"])
    if "overrides" in entry:
        _validate_overrides_block(slug, entry["overrides"])


def _load_events() -> dict:
    if not EVENTS_PATH.exists():
        raise RuntimeError(f"events.json not found at {EVENTS_PATH}")
    with open(EVENTS_PATH, encoding="utf-8") as f:
        raw = json.load(f)
    if not isinstance(raw, dict):
        raise ValueError("events.json must be a top-level object mapping slug -> event")
    for slug, entry in raw.items():
        _validate_event(slug, entry)
    return raw


# ---------------------------------------------------------------------------
# Derived registry state: EVENTS (full registry: all launch events -- real +
# stubs -- AND evergreen (no-date) products, in events.json's own order,
# consumed directly by GET /api/events (api/main.py) and by
# event_selection.py) plus everything computed from it. Built by
# _derive_registry() below so it can be recomputed from a fresh on-disk read
# of events.json / data/hn.csv at any time -- see reload_events().
# ---------------------------------------------------------------------------


def _derive_registry() -> dict:
    """Read events.json and data/hn.csv fresh from disk and compute every
    module-level global this module derives from the registry. Called once
    at import time (via `globals().update(_derive_registry())` below) and
    again by the public reload_events() so a background job that appends a
    stub entry to events.json is picked up by an already-running process
    with no restart.
    """
    events = _load_events()

    # Launches (real launches only -- have both a `date` and a `series`
    # block; the 7 stubs have a `date` but no `series` yet and are
    # intentionally excluded here, see module docstring).
    launches = {
        slug: {"name": e["name"], "date": e["date"]}
        for slug, e in events.items()
        if "date" in e and "series" in e
    }

    # DiD: treated repo per launch. Control is fixed at DID_CONTROL_REPO for
    # all launches -- did.py's own check_parallel_trends() self-diagnoses a
    # bad pairing and the frontend already renders that as a critical banner
    # state, so a uniform control is safe and simpler than varying it.
    event_repos = {
        slug: events[slug]["series"]["github"]["repo"]
        for slug in launches if "github" in events[slug]["series"]
    }

    # CausalImpact: treated Trends term per launch. Covariates = the other
    # trends-source registry entries, resolved automatically at call time by
    # causal_impact.py (unchanged) / event_selection.select_ci_covariates.
    ci_treated_by_launch = {
        slug: events[slug]["series"]["trends"]["term"]
        for slug in launches if "trends" in events[slug]["series"]
    }

    # SyntheticControl: treated HN term per launch.
    sc_treated_by_launch = {
        slug: events[slug]["series"]["hn"]["term"]
        for slug in launches if "hn" in events[slug]["series"]
    }

    # DiD control: today's sole EVERGREEN CANDIDATE FOR DID CONTROL
    # SPECIFICALLY is mistralai/client-python (registry key
    # "mistralai-client"). Note this is a narrower set than "every evergreen
    # github-source registry entry" -- meta-llama/llama also has a github
    # series (see events.json's "llama" entry) but is collected only for
    # future GitHub-signal use / LightRAG corpus provenance, never as a DiD
    # control candidate (see github_signals.py's own REPOS comment) -- so it
    # is deliberately not considered here. event_selection.select_did_control()
    # is the fully generic version (auto-picks among however many evergreen
    # github candidates exist, gated on check_parallel_trends()); it isn't
    # used for this eager derivation because with one real candidate there's
    # no ambiguity to resolve, and because check_parallel_trends() actually
    # FAILS for 2 of the 3 real launches against this control -- a known,
    # already-accepted Phase 1 outcome (see config's EVENT_REPOS comment and
    # event_selection.py's module docstring), not something to gate on here.
    did_control_repo = events["mistralai-client"]["series"]["github"]["repo"]

    # SyntheticControl donor pools per launch. Automatically selected via
    # event_selection.select_sc_donors (own-launch contamination z-score
    # audit, reusing donor_audit.audit_donor_contamination), honoring
    # events.json's `overrides.synthetic_control.donors` escape hatch where
    # present (today: gemini-3-pro only, keeping GPT-5 in its pool despite
    # the audit flagging it -- a deliberate, already-committed Phase 1
    # decision, see events.json). Read fresh each call since a collector may
    # have appended new rows since the process started.
    hn_df = pd.read_csv(DATA_DIR / "hn.csv", parse_dates=["week"])
    sc_donor_pools = {
        slug: event_selection.select_sc_donors(slug, events, hn_df)
        for slug in sc_treated_by_launch
    }

    # Legacy singular defaults (module-level fallback params in did.py /
    # synthetic_control.py / causal_impact.py, e.g.
    # `TREATED = config.CI_TREATED`) -- point at the same launch each always
    # defaulted to.
    did_treated_repo = event_repos["claude-opus-4"]
    ci_treated, ci_covariates = (
        ci_treated_by_launch["gpt-5"],
        [v for k, v in ci_treated_by_launch.items() if k != "gpt-5"],
    )
    sc_donors = sc_donor_pools["gemini-3-pro"]

    return {
        "EVENTS": events,
        "LAUNCHES": launches,
        "EVENT_REPOS": event_repos,
        "CI_TREATED_BY_LAUNCH": ci_treated_by_launch,
        "SC_TREATED_BY_LAUNCH": sc_treated_by_launch,
        "DID_CONTROL_REPO": did_control_repo,
        "SC_DONOR_POOLS": sc_donor_pools,
        "DID_TREATED_REPO": did_treated_repo,
        "CI_TREATED": ci_treated,
        "CI_COVARIATES": ci_covariates,
        "SC_DONORS": sc_donors,
    }


globals().update(_derive_registry())


def launch_date(slug: str | None) -> str | None:
    return LAUNCHES[slug]["date"] if slug else None


def reload_events() -> dict:
    """Re-read events.json and data/hn.csv from disk and rebind every
    module-level global this module derives from the registry, in place.

    Call this immediately after writing to events.json and before invoking
    did.run()/causal_impact.run()/synthetic_control.run()/
    event_selection.select_*() for the affected slug -- those functions read
    config.EVENTS/config.LAUNCHES/etc. at CALL time via `import config`, not
    at their own import time, so a rebind here is visible to them
    immediately with no process restart needed. Returns the updated EVENTS.
    """
    globals().update(_derive_registry())
    return EVENTS


# ---------------------------------------------------------------------------
# PRODUCTS: slug -> (source, term, launch_slug_or_None), shape matches
# api/main.py's PRODUCTS. Derived from a small slug->registry-key alias map
# (these slugs are frontend/API routing labels, e.g. "openai-sdk", that
# don't 1:1 match events.json's launch slugs, so the alias map is the one
# piece of this file that's still a literal, not derived).
# ---------------------------------------------------------------------------

PRODUCT_SLUG_MAP = {
    "anthropic-sdk":    ("github", "claude-opus-4"),
    "mistralai-client": ("github", "mistralai-client"),
    "chatgpt":          ("trends", "gpt-5"),
    "claude-ai":        ("trends", "claude-opus-4"),
    "gemini-ai":        ("trends", "gemini-3-pro"),
    "gemini":           ("hn",     "gemini-3-pro"),
    "claude":           ("hn",     "claude-opus-4"),
    "gpt-5":            ("hn",     "gpt-5"),
    "llama":            ("hn",     "llama"),
    "mistral":          ("hn",     "mistral"),
    "deepseek":         ("hn",     "deepseek"),
    "openai-sdk":       ("github", "gpt-5"),
    "gemini-sdk":       ("github", "gemini-3-pro"),
}


def _series_value(source: str, registry_key: str) -> str:
    block = EVENTS[registry_key]["series"][source]
    return block["repo"] if source == "github" else block["term"]


PRODUCTS = {
    slug: (source, _series_value(source, key), key if key in LAUNCHES else None)
    for slug, (source, key) in PRODUCT_SLUG_MAP.items()
}

# ---------------------------------------------------------------------------
# Registry accessors for the collectors (trends_signals.py / hn_signals.py /
# github_signals.py): the union of every configured series entry for that
# source, across the whole registry (launches + evergreen products). Entries
# without a series block (the 7 stubs) contribute nothing.
# ---------------------------------------------------------------------------


def trends_terms() -> list[str]:
    return [e["series"]["trends"]["term"] for e in EVENTS.values() if "trends" in (e.get("series") or {})]


def hn_terms() -> list[str]:
    return [e["series"]["hn"]["term"] for e in EVENTS.values() if "hn" in (e.get("series") or {})]


# Repos collected proactively for future GitHub-signal use / LightRAG corpus
# provenance but not (yet) wired to any method as a treated/control series --
# see github_signals.py's own REPOS comment. Deliberately NOT modeled as a
# registry `series.github` entry: doing so would make it a second
# "evergreen github-source product," which would make DiD control
# auto-selection (event_selection.select_did_control) ambiguous between it
# and mistralai/client-python -- meta-llama/llama fails check_parallel_trends
# for 2 of the 3 real launches, so treating it as a candidate control would
# silently pick a DIFFERENT control than the one already committed. Kept
# here as an explicit, documented addition to the collector's fetch list
# instead.
_FUTURE_GITHUB_REPOS = ["meta-llama/llama"]


def github_repos() -> list[str]:
    registry_repos = [e["series"]["github"]["repo"] for e in EVENTS.values() if "github" in (e.get("series") or {})]
    return registry_repos + [r for r in _FUTURE_GITHUB_REPOS if r not in registry_repos]
