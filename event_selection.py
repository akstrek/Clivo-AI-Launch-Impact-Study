"""
event_selection.py
-------------------
Generic automatic donor/covariate/control selection (Phase 2 of
clivo_revision_plan.md). Promotes the contamination-audit heuristic
(donor_audit.audit_donor_contamination) from a one-off hand-curated
judgment call (the old hardcoded config.SC_DONOR_POOLS) into the actual
default selection mechanism, so it generalises to however many "registry"
entries events.json ends up holding -- not just today's 3 launches.

Each function is a pure function of an explicit `events` registry dict (the
loaded events.json, e.g. config.EVENTS) plus whatever raw signal dataframe
it needs. `select_sc_donors` / `select_ci_covariates` import only
`donor_audit` (pandas/numpy) -- NOT config.py -- so config.py can safely
import THIS module for its own SC_DONOR_POOLS derivation with zero
circular-import risk.

`select_did_control` is the one exception: check_parallel_trends() lives in
did.py, which itself imports config.py (and matplotlib) at module load. It
is imported lazily, inside the function body, purely as defensive hygiene --
config.py does NOT call select_did_control for its own eager DID_CONTROL_REPO
derivation (there is exactly one evergreen github-source candidate today, so
no ambiguity to resolve; see config.py's own comment), but keeping the import
lazy means this module's own top-level import stays cheap regardless of who
calls it.

Empirical notes from verifying these against the 3 already-committed launches
(see the verification pass run during Phase 2 implementation):

  - SC donors: the raw z-score contamination filter (>~2 pre-period std)
    usefully excludes 2 of 5 hn-source candidates (Claude for gpt-5's pool,
    GPT-5 for claude-opus-4's pool) while leaving Gemini/Llama/Mistral/
    DeepSeek -- exactly reproducing config.SC_DONOR_POOLS's already-verified
    gpt-5/claude-opus-4 pools. gemini-3-pro is the one launch that needs the
    events.json override (GPT-5 back in), matching the deliberate Phase 1
    decision documented in config.py's old SC_DONOR_POOLS comment.

  - CI covariates: deliberately NOT filtered by the same contamination check.
    Google Trends co-normalises all terms fetched in the same batch, so
    EVERY term's own launch registers as a sharp z-score deviation almost by
    construction (measured directly against data/trends.csv: ChatGPT z=2.69,
    Claude AI z=8.29, Gemini AI z=2.41 -- all three exceed the 2.0 threshold
    in their own window). Applying the SC-donor-style filter here would
    exclude every candidate for every launch, leaving zero covariates, which
    does not match (and would break) the already-committed causal_impact.py
    behavior. This is exactly the scenario causal_impact.py's own
    `donor_pool_caveat` already documents and mitigates differently -- via
    the covariate joint-significance F-test + naive-baseline fallback, not
    per-covariate exclusion. select_ci_covariates therefore returns every
    other trends-source registry entry unfiltered (still runs the audit as a
    printed diagnostic, matching the Phase 1 "printed check, not a blocking
    gate" precedent) and leaves the existing downstream mitigation in place.

  - DiD control: check_parallel_trends() actually FAILS for 2 of the 3 real
    launches (gpt-5, gemini-3-pro) against the one evergreen candidate
    (mistralai/client-python) -- measured directly against data/github.csv.
    Phase 1 already knows this and deliberately uses the single evergreen
    candidate for all 3 launches regardless (see config.py's EVENT_REPOS
    comment: "did.py's own check_parallel_trends() self-diagnoses a bad
    pairing and the frontend already renders that as a critical banner
    state, so a uniform control is safe and simpler than varying it").
    select_did_control's generic "if none pass, mark unavailable" rule is
    therefore relaxed with one fallback: when exactly one evergreen
    candidate exists (today's case), it is returned regardless of whether it
    passes, reproducing Phase 1's committed choice instead of silently
    disabling DiD for 2 of the 3 launches. "None pass" only returns
    unavailable (None) when there are zero evergreen candidates, or more
    than one and none of them pass -- genuine ambiguity with no safe
    default.
"""
from __future__ import annotations

import pandas as pd

from donor_audit import audit_donor_contamination


def _registry_series(events: dict, source: str, exclude_key: str, exclude_value: str
                      ) -> list[tuple[str, str, str | None]]:
    """Every OTHER registry entry (launch or evergreen) that has a `source`
    series, as (registry_key, term_or_repo, own_launch_date_or_None), in
    events.json's own registry order."""
    out = []
    for key, entry in events.items():
        if key == exclude_key:
            continue
        series = entry.get("series") or {}
        src = series.get(source)
        if not src:
            continue
        value = src.get("repo") if source == "github" else src.get("term")
        if value is None or value == exclude_value:
            continue
        out.append((key, value, entry.get("date")))
    return out


def select_sc_donors(launch_slug: str, events: dict, hn_df: pd.DataFrame) -> list[str]:
    """SyntheticControl donors: every other registry entry with an `hn`
    series, excluding any whose OWN post-launch HN mean deviates sharply
    from its own pre-launch mean (own-launch contamination -- see
    donor_audit.audit_donor_contamination). Honors
    events[launch_slug]["overrides"]["synthetic_control"]["donors"] as an
    escape hatch, checked first.
    """
    launch = events[launch_slug]
    override = (launch.get("overrides") or {}).get("synthetic_control", {}).get("donors")
    if override is not None:
        return list(override)

    treated_term = launch["series"]["hn"]["term"]
    candidates = _registry_series(events, "hn", launch_slug, treated_term)

    donors = []
    for _key, term, own_date in candidates:
        audit = audit_donor_contamination(term, own_date, hn_df, value_col="post_count")
        if not audit["contaminated"]:
            donors.append(term)
    return donors


def select_ci_covariates(launch_slug: str, events: dict, trends_df: pd.DataFrame) -> list[str]:
    """CausalImpact covariates: every other registry entry with a `trends`
    series. NOT filtered by the contamination audit -- see module docstring
    for why (Trends co-normalization makes every term's own launch register
    as "contaminated", which would zero out every launch's covariate pool).
    The audit still runs as a printed diagnostic for visibility. Honors
    events[launch_slug]["overrides"]["causal_impact"]["covariates"] if
    present (not used by any of today's 3 launches).
    """
    launch = events[launch_slug]
    override = (launch.get("overrides") or {}).get("causal_impact", {}).get("covariates")
    if override is not None:
        return list(override)

    treated_term = launch["series"]["trends"]["term"]
    candidates = _registry_series(events, "trends", launch_slug, treated_term)

    covariates = []
    for _key, term, own_date in candidates:
        audit_donor_contamination(term, own_date, trends_df, value_col="interest")  # diagnostic only
        covariates.append(term)
    return covariates


def select_did_control(launch_slug: str, events: dict, github_df: pd.DataFrame) -> str | None:
    """DiD control: among registry entries with a `github` series and NO
    `date` of their own ("evergreen" candidates), auto-select whichever
    passes did.py's own check_parallel_trends() against the treated repo. If
    more than one passes, prefer the best-fitting (highest pre-period
    p-value -- i.e. least evidence of diverging pre-trends). If none pass,
    fall back to the sole evergreen candidate when there is exactly one (see
    module docstring); otherwise the event is unavailable for DiD (None).
    Honors events[launch_slug]["overrides"]["did"]["control"] if present.
    """
    import did  # lazy import: did.py pulls in matplotlib/statsmodels + config

    launch = events[launch_slug]
    override = (launch.get("overrides") or {}).get("did", {}).get("control")
    if override is not None:
        return override

    treated_repo = launch["series"]["github"]["repo"]
    launch_date  = pd.Timestamp(launch["date"])
    launch_week  = launch_date - pd.Timedelta(days=launch_date.dayofweek)

    evergreen_candidates = [
        entry["series"]["github"]["repo"]
        for entry in events.values()
        if "date" not in entry and (entry.get("series") or {}).get("github")
        and entry["series"]["github"]["repo"] != treated_repo
    ]

    passing = []
    for control_repo in evergreen_candidates:
        panel = did.build_panel(github_df, treatment=treated_repo, control=control_repo,
                                 launch_week=launch_week)
        pt = did.check_parallel_trends(panel)
        if pt["pass"]:
            passing.append((control_repo, pt["p_value"]))

    if passing:
        passing.sort(key=lambda x: -x[1])  # highest p-value = most parallel
        return passing[0][0]

    if len(evergreen_candidates) == 1:
        return evergreen_candidates[0]
    return None
