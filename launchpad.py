"""
launchpad.py
------------------
Stage 1 of Phase 2b (self-service event onboarding, see
Phase2b_onboarding_proposal.md / clivo_revision_plan.md). Implements the
background job pipeline that turns a human-supplied candidate (event name +
date + optional GitHub repo / Trends term / HN term) into a fully
precomputed, human-reviewed events.json entry -- without anyone hand-editing
events.json or running a collector script directly.

This module has NO web-framework dependency and no auth of its own -- it is
the orchestration layer Stage 2 (a FastAPI `/api/launchpad/*` router, calling
`run_pipeline()` via `BackgroundTasks`, plus the `X-Launchpad-Key` gate the
proposal recommends) will sit on top of. `JobStore` is an in-memory,
single-process job table; nothing here is durable across a process restart
(also a Stage 2+ concern -- fine for a single admin, single-instance host;
Launchpad is not deployed publicly yet and its eventual host is a separate,
unresolved question now that Railway's trial has expired).

Pipeline state machine (see clivo_revision_plan.md's Phase 2b task):

    queued -> probing -> collecting_github/collecting_trends/collecting_hn
      -> auditing -> selecting -> precomputing -> awaiting_review
      -> publishing -> published                       (or) -> rejected
      (any step) -> failed

Every stage function (`probe_candidate`, `collect_candidate`,
`audit_and_select`, `precompute`) mutates the job dict returned by
`JobStore.get_job()` in place and is individually defensive: a failure
fetching one source, auditing one candidate donor, or running one method's
`run()` is caught and recorded per-source/per-method, never allowed to raise
out of the stage function itself (per-source/per-method partial failure is
an expected, normal outcome -- see module docstring in the task spec).
`run_pipeline()` adds one more layer of defense around the whole sequence so
a genuinely unexpected exception still lands the job in `failed` instead of
crashing whatever's driving this (a FastAPI BackgroundTask, in Stage 2).

SLUG NOTE: `_derive_slug()` implements the generic "lowercase, non-alnum ->
-, collapse, strip" rule from the task spec. But events.json's Phase 2
backfill already seeded 7 name+date-only stubs (e.g. "glm-5.2") whose keys
do NOT always round-trip through that generic rule -- "GLM-5.2" slugifies
to "glm-5-2" (both "-" and "." are non-alphanumeric, and they aren't
adjacent here, so they each become their own "-"), not "glm-5.2". So
`create_job()` first checks for an existing events.json entry with the
exact same `name` (case-insensitively) and reuses ITS key if found, before
falling back to the generic slugify + collision-suffix rule. This lets
onboarding a real launch whose name+date stub already exists (the normal
case Phase 2's backfill list anticipates) complete that exact stub instead
of silently creating a sibling key next to it.
"""
from __future__ import annotations

import copy
import json
import os
import re
import shutil
import threading
import uuid
from datetime import date as _date
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests

import causal_impact
import config
import did
import event_selection
import github_publish
import github_signals
import hn_signals
import synthetic_control
import trends_signals
from donor_audit import audit_donor_contamination

# ---------------------------------------------------------------------------
# Slug derivation
# ---------------------------------------------------------------------------


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    return slug or "event"


def _find_existing_stub_key(events: dict, name: str) -> str | None:
    """Return the events.json key of an existing entry whose `name` matches
    (case-insensitively), if any -- see module docstring's SLUG NOTE."""
    name_norm = (name or "").strip().lower()
    if not name_norm:
        return None
    for key, entry in events.items():
        if isinstance(entry, dict) and isinstance(entry.get("name"), str) \
                and entry["name"].strip().lower() == name_norm:
            return key
    return None


def _derive_slug(events: dict, name: str) -> str:
    reused = _find_existing_stub_key(events, name)
    if reused is not None:
        return reused
    slug = _slugify(name)
    if slug not in events:
        return slug
    base, n = slug, 2
    while f"{base}-{n}" in events:
        n += 1
    return f"{base}-{n}"


# ---------------------------------------------------------------------------
# JobStore
# ---------------------------------------------------------------------------


class JobStore:
    """In-memory job table. All CRUD access goes through these lock-guarded
    classmethods; stage functions below read a job dict via `get_job()` and
    mutate it directly afterward (single-writer-per-job in practice, since
    `run_pipeline()` drives one job's stages sequentially) -- consistent
    with this being a Stage-1, single-process implementation."""

    _jobs: dict[str, dict] = {}
    _lock = threading.Lock()

    @classmethod
    def create_job(cls, candidate: dict, auto_publish: bool = True) -> str:
        job_id = uuid.uuid4().hex
        with cls._lock:
            slug = _derive_slug(config.EVENTS, candidate.get("name") or "")
            job = {
                "job_id": job_id,
                "status": "queued",
                "auto_publish": bool(auto_publish),
                "created_at": datetime.now(timezone.utc).isoformat(),
                "candidate": {
                    "slug": slug,
                    "name": candidate.get("name"),
                    "date": candidate.get("date"),
                    "github_repo": candidate.get("github_repo") or None,
                    "trends_term": candidate.get("trends_term") or None,
                    "hn_term": candidate.get("hn_term") or None,
                },
                "log": [],
                "sources": {
                    "github": {"supplied": candidate.get("github_repo") or None,
                               "probe_passed": None, "reason": None,
                               "collected": False, "collect_reason": None},
                    "trends": {"supplied": candidate.get("trends_term") or None,
                               "probe_passed": None, "reason": None,
                               "collected": False, "collect_reason": None},
                    "hn": {"supplied": candidate.get("hn_term") or None,
                           "probe_passed": None, "reason": None,
                           "collected": False, "collect_reason": None},
                },
                "per_method": {
                    "did":               {"available": None, "reason": None, "result": None},
                    "causal-impact":     {"available": None, "reason": None, "result": None},
                    "synthetic-control": {"available": None, "reason": None, "result": None},
                },
                "selection": {
                    "sc_donors":     {"selected": [], "candidates": []},
                    "ci_covariates": {"selected": [], "candidates": []},
                    "did_control":   {"selected": None, "candidates": []},
                },
                "staging_dir": {"data": None, "plots": None},
                "registry_written": False,
                "_pristine_events_text": None,
            }
            cls._jobs[job_id] = job
        reused = _find_existing_stub_key(config.EVENTS, candidate.get("name") or "") == slug
        cls.append_log(job_id, "create_job", "info",
                        f"job created for candidate name={candidate.get('name')!r} -> slug={slug!r}"
                        + (" (reusing existing events.json stub)" if reused else ""))
        return job_id

    @classmethod
    def get_job(cls, job_id: str) -> dict | None:
        with cls._lock:
            return cls._jobs.get(job_id)

    @classmethod
    def list_jobs(cls) -> list[dict]:
        with cls._lock:
            return list(cls._jobs.values())

    @classmethod
    def append_log(cls, job_id: str, step: str, level: str, detail: str) -> None:
        with cls._lock:
            job = cls._jobs.get(job_id)
            if job is None:
                return
            job["log"].append({
                "ts": datetime.now(timezone.utc).isoformat(),
                "step": step,
                "level": level,
                "detail": detail,
            })
        marker = {"info": "  ", "warning": "! ", "error": "X "}.get(level, "  ")
        print(f"[launchpad] {marker}{step}: {detail}")

    @classmethod
    def set_status(cls, job_id: str, status: str) -> None:
        with cls._lock:
            job = cls._jobs.get(job_id)
            if job is None:
                return
            job["status"] = status
        print(f"[launchpad] job {job_id} -> {status}")


# ---------------------------------------------------------------------------
# probing
# ---------------------------------------------------------------------------


def probe_candidate(job_id: str) -> None:
    """Cheap existence checks (sub-second, no real collector pull):
      - GitHub: single `GET /repos/{owner}/{repo}` via github_signals.repo_meta().
      - HN: single Algolia search_by_date call, hitsPerPage=0, no date filter --
        nbHits > 0 means the term has ANY historical HN presence.
      - Trends: no cheap existence check is possible (a real pull IS the
        check -- see Phase2b_onboarding_proposal.md section 1c). The only
        thing checkable here is the 5-term batch-comparability cap: does
        adding this candidate's term push the registry's Trends batch to 6+
        terms? If so, Trends/CausalImpact are skipped for this candidate
        without spending a real pull.
    Fails the whole job (status -> "failed") only for an unrecoverable early
    error: missing/invalid name or date, or literally no source field
    supplied at all.
    """
    JobStore.set_status(job_id, "probing")
    job = JobStore.get_job(job_id)
    if job is None:
        return
    candidate = job["candidate"]

    try:
        name = candidate.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("candidate name is missing/invalid")
        date_str = candidate.get("date")
        try:
            _date.fromisoformat(date_str)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"candidate date {date_str!r} is not a valid YYYY-MM-DD date") from exc
        if not any([candidate.get("github_repo"), candidate.get("trends_term"), candidate.get("hn_term")]):
            raise ValueError("no source fields supplied (github_repo/trends_term/hn_term all blank)")
    except ValueError as exc:
        JobStore.append_log(job_id, "probing", "error", str(exc))
        JobStore.set_status(job_id, "failed")
        job["failure"] = {"step": "probing", "error": str(exc)}
        return

    # -- GitHub -------------------------------------------------------------
    gh = candidate.get("github_repo")
    if gh:
        try:
            if "/" not in gh:
                raise ValueError(f"github_repo {gh!r} must be 'owner/name'")
            owner, repo = gh.split("/", 1)
            forks = github_signals.repo_meta(owner, repo)
            job["sources"]["github"].update({
                "probe_passed": True, "reason": f"repo exists (forks_count={forks})",
            })
            JobStore.append_log(job_id, "probing", "info", f"GitHub {gh}: exists, forks_count={forks}")
        except Exception as exc:
            job["sources"]["github"].update({"probe_passed": False, "reason": str(exc)})
            JobStore.append_log(job_id, "probing", "warning", f"GitHub {gh}: probe failed -- {exc}")
    else:
        job["sources"]["github"].update({"probe_passed": None, "reason": "not supplied"})

    # -- HN -------------------------------------------------------------------
    hn = candidate.get("hn_term")
    if hn:
        try:
            r = requests.get(hn_signals.API_BASE,
                              params={"query": hn, "tags": "story", "hitsPerPage": 0}, timeout=20)
            r.raise_for_status()
            nb_hits = r.json().get("nbHits", 0)
            passed = nb_hits > 0
            job["sources"]["hn"].update({
                "probe_passed": passed,
                "reason": f"nbHits={nb_hits}" if passed else "term has zero historical HN hits",
            })
            JobStore.append_log(job_id, "probing", "info" if passed else "warning", f"HN '{hn}': nbHits={nb_hits}")
        except Exception as exc:
            job["sources"]["hn"].update({"probe_passed": False, "reason": str(exc)})
            JobStore.append_log(job_id, "probing", "warning", f"HN '{hn}': probe failed -- {exc}")
    else:
        job["sources"]["hn"].update({"probe_passed": None, "reason": "not supplied"})

    # -- Trends (batch-cap pre-flight only) ------------------------------------
    tt = candidate.get("trends_term")
    if tt:
        existing_terms = config.trends_terms()
        projected = len(existing_terms) + (0 if tt in existing_terms else 1)
        if projected >= 6:
            reason = (f"Trends 5-term batch cap: adding '{tt}' would bring the batch to "
                      f"{projected} terms -- skipping Trends/CausalImpact without spending a real pull")
            job["sources"]["trends"].update({"probe_passed": False, "reason": reason})
            JobStore.append_log(job_id, "probing", "warning", reason)
        else:
            reason = f"batch cap ok ({projected}/5 terms after adding)"
            job["sources"]["trends"].update({"probe_passed": True, "reason": reason})
            JobStore.append_log(job_id, "probing", "info", reason)
    else:
        job["sources"]["trends"].update({"probe_passed": None, "reason": "not supplied"})


# ---------------------------------------------------------------------------
# collecting
# ---------------------------------------------------------------------------


def collect_candidate(job_id: str) -> None:
    """Runs only for sources that passed probing AND were supplied. Stages
    data/{github,trends,hn}.csv into data/_pending/{job_id}/ (copy of the
    real files first), then overwrites/appends with the candidate's real
    pulled data:
      - GitHub: append the candidate repo's weekly fork rows.
      - HN: append the candidate term's weekly post-count rows.
      - Trends: FULL-BATCH OVERWRITE (not append) -- Trends only returns a
        comparable 0-100 index within one batch call, so the candidate's
        term must be re-pulled together with every existing registry term
        for the whole staged file to stay internally comparable.
    """
    job = JobStore.get_job(job_id)
    if job is None or job["status"] == "failed":
        return
    candidate = job["candidate"]
    slug = candidate["slug"]
    sources = job["sources"]

    data_pending = config.DATA_DIR / "_pending" / job_id
    plots_pending = config.PLOTS_DIR / "_pending" / job_id
    data_pending.mkdir(parents=True, exist_ok=True)
    plots_pending.mkdir(parents=True, exist_ok=True)
    job["staging_dir"] = {"data": str(data_pending), "plots": str(plots_pending)}

    for fname in ("github.csv", "trends.csv", "hn.csv"):
        shutil.copyfile(config.DATA_DIR / fname, data_pending / fname)
    JobStore.append_log(job_id, "collecting", "info", f"staged base CSVs into {data_pending}")

    # -- GitHub ---------------------------------------------------------------
    gh = candidate.get("github_repo")
    if gh and sources["github"]["probe_passed"]:
        JobStore.set_status(job_id, "collecting_github")
        try:
            owner, repo = gh.split("/", 1)
            total_forks = github_signals.repo_meta(owner, repo)
            weekly = github_signals.collect_weekly(owner, repo, total_forks)
            rows = [{"week": github_signals.week_monday(*yw), "repo": gh, "forks_added": v}
                    for yw, v in sorted(weekly.items())]
            gh_path = data_pending / "github.csv"
            gh_df = pd.read_csv(gh_path, parse_dates=["week"])
            new_df = pd.DataFrame(rows)
            new_df["week"] = pd.to_datetime(new_df["week"])
            gh_df = pd.concat([gh_df[gh_df["repo"] != gh], new_df], ignore_index=True) \
                      .sort_values(["repo", "week"])
            gh_df.to_csv(gh_path, index=False)
            sources["github"]["collected"] = True
            JobStore.append_log(job_id, "collecting_github", "info",
                                 f"collected {len(rows)} weekly rows for {gh}")
        except Exception as exc:
            sources["github"]["collected"] = False
            sources["github"]["collect_reason"] = str(exc)
            JobStore.append_log(job_id, "collecting_github", "error", f"GitHub collection failed: {exc}")
    else:
        sources["github"]["collected"] = False
        sources["github"]["collect_reason"] = "skipped (not supplied or failed probing)"

    # -- Trends -----------------------------------------------------------------
    tt = candidate.get("trends_term")
    if tt and sources["trends"]["probe_passed"]:
        JobStore.set_status(job_id, "collecting_trends")
        try:
            all_terms = config.trends_terms()
            if tt not in all_terms:
                all_terms = all_terms + [tt]
            raw = trends_signals.fetch_trends(all_terms, trends_signals.TIMEFRAME)
            if "isPartial" in raw.columns:
                raw = raw.drop(columns=["isPartial"])
            df_long = (
                raw.reset_index().rename(columns={"date": "week"})
                   .melt(id_vars="week", var_name="term", value_name="interest")
            )
            df_long["week"] = pd.to_datetime(df_long["week"]).dt.strftime("%Y-%m-%d")
            df_long = df_long.sort_values(["term", "week"]).reset_index(drop=True)
            df_long.to_csv(data_pending / "trends.csv", index=False)
            sources["trends"]["collected"] = True
            JobStore.append_log(job_id, "collecting_trends", "info",
                                 f"full-batch pull for {all_terms} -> {len(df_long)} rows "
                                 f"(staged trends.csv fully overwritten)")
        except Exception as exc:
            sources["trends"]["collected"] = False
            sources["trends"]["collect_reason"] = str(exc)
            JobStore.append_log(job_id, "collecting_trends", "error", f"Trends collection failed: {exc}")
    else:
        sources["trends"]["collected"] = False
        sources["trends"]["collect_reason"] = "skipped (not supplied or failed probing/batch-cap)"

    # -- HN ---------------------------------------------------------------------
    hn = candidate.get("hn_term")
    if hn and sources["hn"]["probe_passed"]:
        JobStore.set_status(job_id, "collecting_hn")
        try:
            weeks = hn_signals.mondays_between(hn_signals.START_DATE, hn_signals.END_DATE)
            rows = []
            for week_start in weeks:
                week_end = week_start + timedelta(weeks=1)
                count = hn_signals.fetch_count(hn, week_start, week_end)
                rows.append({"week": week_start.strftime("%Y-%m-%d"), "term": hn, "post_count": count})
            hn_path = data_pending / "hn.csv"
            hn_df = pd.read_csv(hn_path, parse_dates=["week"])
            new_df = pd.DataFrame(rows)
            new_df["week"] = pd.to_datetime(new_df["week"])
            hn_df = pd.concat([hn_df[hn_df["term"] != hn], new_df], ignore_index=True) \
                      .sort_values(["term", "week"])
            hn_df.to_csv(hn_path, index=False)
            n_failed = sum(1 for r in rows if r["post_count"] < 0)
            sources["hn"]["collected"] = True
            if n_failed:
                sources["hn"]["collect_reason"] = f"{n_failed}/{len(rows)} weeks failed (-1 sentinel)"
            JobStore.append_log(job_id, "collecting_hn", "info",
                                 f"collected {len(rows)} weekly rows for '{hn}' ({n_failed} failed)")
        except Exception as exc:
            sources["hn"]["collected"] = False
            sources["hn"]["collect_reason"] = str(exc)
            JobStore.append_log(job_id, "collecting_hn", "error", f"HN collection failed: {exc}")
    else:
        sources["hn"]["collected"] = False
        sources["hn"]["collect_reason"] = "skipped (not supplied or failed probing)"

    # -- Provisional per-method availability (refined again after precompute) --
    job["per_method"]["did"]["available"] = bool(sources["github"]["collected"])
    job["per_method"]["did"]["reason"] = None if sources["github"]["collected"] else sources["github"]["collect_reason"]
    job["per_method"]["causal-impact"]["available"] = bool(sources["trends"]["collected"])
    job["per_method"]["causal-impact"]["reason"] = None if sources["trends"]["collected"] else sources["trends"]["collect_reason"]
    job["per_method"]["synthetic-control"]["available"] = bool(sources["hn"]["collected"])
    job["per_method"]["synthetic-control"]["reason"] = None if sources["hn"]["collected"] else sources["hn"]["collect_reason"]


# ---------------------------------------------------------------------------
# auditing + selecting
# ---------------------------------------------------------------------------


def audit_and_select(job_id: str) -> None:
    """Runs donor_audit.audit_donor_contamination() against the STAGED data
    for every candidate donor/covariate/control in each method's pool (not
    just the ones that end up auto-selected), then calls
    event_selection.select_sc_donors/select_ci_covariates/select_did_control
    against an in-memory candidate events dict (deepcopy of config.EVENTS
    with the candidate spliced in) -- events.json itself is NOT written
    here."""
    job = JobStore.get_job(job_id)
    if job is None or job["status"] == "failed":
        return
    JobStore.set_status(job_id, "auditing")

    candidate = job["candidate"]
    slug = candidate["slug"]
    sources = job["sources"]
    staging = job["staging_dir"]
    if not staging.get("data"):
        JobStore.append_log(job_id, "auditing", "warning", "no staged data -- nothing to audit")
        JobStore.set_status(job_id, "selecting")
        return
    data_pending = Path(staging["data"])

    events = copy.deepcopy(config.EVENTS)
    series: dict = {}
    if sources["github"]["collected"]:
        series["github"] = {"repo": candidate["github_repo"]}
    if sources["trends"]["collected"]:
        series["trends"] = {"term": candidate["trends_term"]}
    if sources["hn"]["collected"]:
        series["hn"] = {"term": candidate["hn_term"]}
    events[slug] = {"name": candidate["name"], "date": candidate["date"]}
    if series:
        events[slug]["series"] = series

    github_df = pd.read_csv(data_pending / "github.csv", parse_dates=["week"])
    trends_df = pd.read_csv(data_pending / "trends.csv", parse_dates=["week"])
    hn_df = pd.read_csv(data_pending / "hn.csv", parse_dates=["week"])

    selection = {
        "sc_donors":     {"selected": [], "candidates": []},
        "ci_covariates": {"selected": [], "candidates": []},
        "did_control":   {"selected": None, "candidates": []},
    }

    # -- SyntheticControl donor pool --------------------------------------------
    if "hn" in series:
        treated_term = series["hn"]["term"]
        pool = event_selection._registry_series(events, "hn", slug, treated_term)
        cand_list = []
        for _key, term, own_date in pool:
            audit = audit_donor_contamination(term, own_date, hn_df, value_col="post_count")
            included = not audit["contaminated"]
            if audit.get("skipped"):
                reason = "evergreen -- no launch date, contamination audit skipped"
            elif audit["contaminated"]:
                reason = "own-launch contamination (z > 2.0)"
            else:
                reason = "ok"
            cand_list.append({
                "name": term, "z_score": audit.get("z"),
                "pre_mean": audit.get("pre_mean"), "post_mean": audit.get("post_mean"),
                "included": included, "reason": reason,
            })
        try:
            selected = event_selection.select_sc_donors(slug, events, hn_df)
        except Exception as exc:
            selected = []
            JobStore.append_log(job_id, "auditing", "error", f"select_sc_donors failed: {exc}")
        selection["sc_donors"] = {"selected": selected, "candidates": cand_list}
        JobStore.append_log(job_id, "auditing", "info",
                             f"SC donor pool: {len(cand_list)} candidates audited, {len(selected)} selected")

    # -- CausalImpact covariate pool ---------------------------------------------
    if "trends" in series:
        treated_term = series["trends"]["term"]
        pool = event_selection._registry_series(events, "trends", slug, treated_term)
        cand_list = []
        for _key, term, own_date in pool:
            audit = audit_donor_contamination(term, own_date, trends_df, value_col="interest")
            cand_list.append({
                "name": term, "z_score": audit.get("z"), "included": True,
                "reason": ("not filtered -- Trends co-normalization makes every term's own launch "
                           "register as a deviation; see causal_impact.py's donor_pool_caveat"),
            })
        try:
            selected = event_selection.select_ci_covariates(slug, events, trends_df)
        except Exception as exc:
            selected = []
            JobStore.append_log(job_id, "auditing", "error", f"select_ci_covariates failed: {exc}")
        selection["ci_covariates"] = {"selected": selected, "candidates": cand_list}
        JobStore.append_log(job_id, "auditing", "info",
                             f"CI covariate pool: {len(cand_list)} candidates audited, {len(selected)} selected")

    # -- DiD control pool --------------------------------------------------------
    if "github" in series:
        treated_repo = series["github"]["repo"]
        launch_date = pd.Timestamp(candidate["date"])
        launch_week = launch_date - pd.Timedelta(days=launch_date.dayofweek)
        evergreen = [
            entry["series"]["github"]["repo"] for key, entry in events.items()
            if key != slug and "date" not in entry and (entry.get("series") or {}).get("github")
            and entry["series"]["github"]["repo"] != treated_repo
        ]
        cand_list = []
        for control_repo in evergreen:
            try:
                panel = did.build_panel(github_df, treatment=treated_repo, control=control_repo, launch_week=launch_week)
                pt = did.check_parallel_trends(panel)
                cand_list.append({"name": control_repo, "parallel_trends_p": pt["p_value"],
                                   "pass": pt["pass"], "included": False})
            except Exception as exc:
                cand_list.append({"name": control_repo, "parallel_trends_p": None, "pass": None,
                                   "included": False, "reason": str(exc)})
                JobStore.append_log(job_id, "auditing", "warning",
                                     f"DiD control candidate {control_repo} check failed: {exc}")
        try:
            selected = event_selection.select_did_control(slug, events, github_df)
        except Exception as exc:
            selected = None
            JobStore.append_log(job_id, "auditing", "error", f"select_did_control failed: {exc}")
        for c in cand_list:
            if c["name"] == selected:
                c["included"] = True
        selection["did_control"] = {"selected": selected, "candidates": cand_list}
        JobStore.append_log(job_id, "auditing", "info",
                             f"DiD control pool: {len(cand_list)} candidates audited, selected={selected!r}")

    JobStore.set_status(job_id, "selecting")
    job["selection"] = selection
    JobStore.append_log(job_id, "selecting", "info", "auto-selection complete")


# ---------------------------------------------------------------------------
# precomputing
# ---------------------------------------------------------------------------


def precompute(job_id: str, methods: list[str] | None = None) -> None:
    """Writes the candidate's stub into the REAL events.json (first call
    only -- name, date, and only the series blocks that survived
    collecting), calls config.reload_events(), then runs did.run()/
    causal_impact.run()/synthetic_control.run() per viable method with
    data_dir/plots_dir pointed at the job's staging dirs. Each method's
    run() is caught independently. The "selecting" stage's chosen
    donors/covariates/control are always passed explicitly (not left to
    registry defaults) so an applied override actually changes the result.

    `methods`: optional subset (e.g. ["synthetic-control"]) -- used by
    apply_override() to re-run only the affected method(s). None (default)
    means "every method whose required source was collected".
    """
    job = JobStore.get_job(job_id)
    if job is None:
        return
    JobStore.set_status(job_id, "precomputing")

    candidate = job["candidate"]
    slug = candidate["slug"]
    staging = job["staging_dir"]
    if not staging.get("data"):
        JobStore.append_log(job_id, "precomputing", "error", "no staging dir -- collect_candidate must run first")
        JobStore.set_status(job_id, "failed")
        job["failure"] = {"step": "precomputing", "error": "missing staging dir"}
        return
    data_pending = Path(staging["data"])
    plots_pending = Path(staging["plots"])

    events_path = config.EVENTS_PATH
    if job.get("_pristine_events_text") is None:
        job["_pristine_events_text"] = events_path.read_text(encoding="utf-8")

    # Gate on the JOB's own registry_written flag, NOT on "slug not in raw" --
    # `slug` may already exist in events.json as a bare name+date-only stub
    # (the normal case: Phase 2's backfill list already seeded 7 of these,
    # e.g. "glm-5.2", and create_job()'s slug derivation deliberately reuses
    # that exact key -- see module docstring's SLUG NOTE). Checking file
    # presence instead of the job flag would silently skip filling in the
    # series block for every candidate that completes an existing stub,
    # which is the common case, not the exception.
    if not job.get("registry_written"):
        raw = json.loads(events_path.read_text(encoding="utf-8"))
        existing_entry = raw.get(slug)
        entry: dict = dict(existing_entry) if isinstance(existing_entry, dict) else {}
        entry["name"] = candidate["name"]
        entry["date"] = candidate["date"]
        series: dict = {}
        if job["sources"]["github"]["collected"]:
            series["github"] = {"repo": candidate["github_repo"]}
        if job["sources"]["trends"]["collected"]:
            series["trends"] = {"term": candidate["trends_term"]}
        if job["sources"]["hn"]["collected"]:
            series["hn"] = {"term": candidate["hn_term"]}
        if series:
            entry["series"] = series
        raw[slug] = entry
        events_path.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
        job["registry_written"] = True
        JobStore.append_log(job_id, "precomputing", "info",
                             f"wrote events.json['{slug}'] stub (series: {list(series)})")
    config.reload_events()

    methods_to_run = methods if methods is not None else ["did", "causal-impact", "synthetic-control"]

    if "did" in methods_to_run and job["sources"]["github"]["collected"]:
        try:
            control = job["selection"]["did_control"]["selected"]
            if control is None:
                raise RuntimeError("no DiD control candidate available/passing")
            result = did.run(launch_slug=slug, data_dir=str(data_pending), plots_dir=str(plots_pending),
                              control=control)
            job["per_method"]["did"] = {"available": True, "reason": None, "result": result}
            JobStore.append_log(job_id, "precomputing", "info", "DiD precompute succeeded")
        except Exception as exc:
            job["per_method"]["did"] = {
                "available": False, "reason": str(exc),
                "result": job["per_method"]["did"].get("result"),
            }
            JobStore.append_log(job_id, "precomputing", "error", f"DiD precompute failed: {exc}")

    if "causal-impact" in methods_to_run and job["sources"]["trends"]["collected"]:
        try:
            covariates = job["selection"]["ci_covariates"]["selected"]
            result = causal_impact.run(launch_slug=slug, data_dir=str(data_pending), plots_dir=str(plots_pending),
                                        covariates=covariates)
            job["per_method"]["causal-impact"] = {"available": True, "reason": None, "result": result}
            JobStore.append_log(job_id, "precomputing", "info", "CausalImpact precompute succeeded")
        except Exception as exc:
            job["per_method"]["causal-impact"] = {
                "available": False, "reason": str(exc),
                "result": job["per_method"]["causal-impact"].get("result"),
            }
            JobStore.append_log(job_id, "precomputing", "error", f"CausalImpact precompute failed: {exc}")

    if "synthetic-control" in methods_to_run and job["sources"]["hn"]["collected"]:
        try:
            donors = job["selection"]["sc_donors"]["selected"]
            if not donors:
                raise RuntimeError("no non-contaminated donors in pool")
            treated = candidate["hn_term"]
            result = synthetic_control.run(launch_slug=slug, data_dir=str(data_pending), plots_dir=str(plots_pending),
                                            treated=treated, donors=donors, out_suffix=f"_{slug}")
            job["per_method"]["synthetic-control"] = {"available": True, "reason": None, "result": result}
            JobStore.append_log(job_id, "precomputing", "info", "SyntheticControl precompute succeeded")
        except Exception as exc:
            job["per_method"]["synthetic-control"] = {
                "available": False, "reason": str(exc),
                "result": job["per_method"]["synthetic-control"].get("result"),
            }
            JobStore.append_log(job_id, "precomputing", "error", f"SyntheticControl precompute failed: {exc}")


# ---------------------------------------------------------------------------
# run_pipeline: probing -> ... -> awaiting_review (or auto-publish)
# ---------------------------------------------------------------------------


def run_pipeline(job_id: str) -> None:
    """Drives probing through awaiting_review / auto-publish. Intended to be
    the function a Stage 2 API layer calls via FastAPI's BackgroundTasks.
    Wraps the whole sequence in a try/except so an unexpected exception
    anywhere still lands the job in `failed` instead of propagating."""
    try:
        probe_candidate(job_id)
        job = JobStore.get_job(job_id)
        if job is None or job["status"] == "failed":
            return

        collect_candidate(job_id)
        job = JobStore.get_job(job_id)
        if job is None or job["status"] == "failed":
            return

        audit_and_select(job_id)
        job = JobStore.get_job(job_id)
        if job is None or job["status"] == "failed":
            return

        precompute(job_id)
        job = JobStore.get_job(job_id)
        if job is None or job["status"] == "failed":
            return

        JobStore.set_status(job_id, "awaiting_review")
        JobStore.append_log(job_id, "awaiting_review", "info", "job awaiting human review")

        if job.get("auto_publish"):
            publish(job_id)
    except Exception as exc:
        JobStore.append_log(job_id, "run_pipeline", "error", f"unexpected pipeline failure: {exc}")
        job = JobStore.get_job(job_id)
        if job is not None:
            job["failure"] = {"step": "run_pipeline", "error": str(exc)}
            # An unexpectedly-failed job must self-heal the same way a
            # rejected one does -- otherwise a bug anywhere past
            # "precomputing" (which is where events.json actually gets
            # written) leaves a permanent orphaned stub + staging dir behind
            # for every failure, not just the ones a human explicitly
            # rejects.
            _cleanup_registry_and_staging(job, "run_pipeline")
        JobStore.set_status(job_id, "failed")


# ---------------------------------------------------------------------------
# publish / _commit_to_registry seam / reject / unpublish / apply_override
# ---------------------------------------------------------------------------


def _commit_to_registry(files: dict[str, bytes], message: str, job_id: str | None = None) -> str:
    """Real GitHub API commit (no longer a stub, see module docstring).

    Pushes `files` (repo-relative path -> raw bytes) to the live remote as
    ONE atomic commit via github_publish.commit_files() (a GitHub Git Data
    API blob/tree/commit/ref sequence, not sequential Contents-API writes),
    with `message` as the commit message. Results/signals/events/summary are
    served as static files from what's already committed to the repo (see
    scripts/build_static_api.py), so landing this commit is what makes a
    publish visible on the deployed site once Vercel's next build picks it
    up -- there is no separate backend redeploy to wait on for those routes.

    The local filesystem writes in publish()/unpublish() already happened
    by the time this is called; this function performs the actual git/
    network operation and returns the new commit sha. Any exception from
    github_publish.commit_files() (misconfiguration, auth failure, branch
    protection, network error) is logged via JobStore.append_log() before
    being re-raised, so a publish failure shows up in the job's log instead
    of only surfacing as an opaque error further up the call stack.
    """
    repo = os.environ.get("GITHUB_PUBLISH_REPO")
    branch = os.environ.get("GITHUB_PUBLISH_BRANCH", "main")
    token = os.environ.get("GITHUB_PUBLISH_TOKEN")
    try:
        sha = github_publish.commit_files(files, message, repo=repo, branch=branch, token=token)
    except Exception as exc:
        detail = f"commit to GitHub failed: {exc}"
        if job_id:
            JobStore.append_log(job_id, "_commit_to_registry", "error", detail)
        raise RuntimeError(f"Launchpad publish commit failed: {exc}") from exc

    total_bytes = sum(len(v) for v in files.values())
    detail = (f"committed {len(files)} file(s), {total_bytes} bytes total, sha={sha}, "
              f"message={message!r}: " + ", ".join(f"{p} ({len(b)}B)" for p, b in files.items()))
    if job_id:
        JobStore.append_log(job_id, "_commit_to_registry", "info", detail)
    else:
        print(f"[launchpad] [_commit_to_registry] {detail}")
    return sha


def _regen_static_api() -> dict[str, bytes]:
    """Regenerates public/data-api/ (see scripts/build_static_api.py) from
    the current on-disk data/*.json, data/*.csv, and events.json, returning
    every file under it as repo-relative path -> bytes to fold into the same
    commit as the data/plots/events.json changes in publish()/unpublish().

    Results/signals/events/summary are served as plain static files, not by
    a live backend (Railway's trial expired, see config.py's module
    docstring history / README.md), so regenerating and committing this
    directory -- not a backend redeploy -- is what makes a publish, override,
    or unpublish actually change what the deployed site shows, once this
    commit lands and Vercel rebuilds.
    """
    from scripts.build_static_api import OUT_DIR, build_events, build_results, build_signals, build_summary

    build_results()
    build_signals()
    build_events()
    build_summary()

    return {
        path.relative_to(config.BASE_DIR).as_posix(): path.read_bytes()
        for path in sorted(OUT_DIR.rglob("*.json"))
    }


def publish(job_id: str) -> dict:
    """Copies data/_pending/{job_id}/* and plots/_pending/{job_id}/* into
    the real data/ and plots/ dirs, calls the (stubbed) _commit_to_registry
    seam, clears the staging dir, and sets status "published"."""
    job = JobStore.get_job(job_id)
    if job is None:
        return {"error": f"unknown job_id {job_id}"}

    JobStore.set_status(job_id, "publishing")
    staging = job["staging_dir"]
    data_pending = Path(staging["data"]) if staging.get("data") else None
    plots_pending = Path(staging["plots"]) if staging.get("plots") else None

    files_committed: dict[str, bytes] = {}
    if data_pending and data_pending.is_dir():
        for f in sorted(data_pending.iterdir()):
            if f.is_file():
                content = f.read_bytes()
                (config.DATA_DIR / f.name).write_bytes(content)
                files_committed[f"data/{f.name}"] = content
    if plots_pending and plots_pending.is_dir():
        for f in sorted(plots_pending.iterdir()):
            if f.is_file():
                content = f.read_bytes()
                (config.PLOTS_DIR / f.name).write_bytes(content)
                files_committed[f"plots/{f.name}"] = content

    files_committed["events.json"] = config.EVENTS_PATH.read_bytes()
    files_committed.update(_regen_static_api())

    sha = _commit_to_registry(files_committed, f"Publish event '{job['candidate']['slug']}'", job_id=job_id)

    if data_pending and data_pending.is_dir():
        shutil.rmtree(data_pending, ignore_errors=True)
    if plots_pending and plots_pending.is_dir():
        shutil.rmtree(plots_pending, ignore_errors=True)

    JobStore.set_status(job_id, "published")
    JobStore.append_log(job_id, "publishing", "info",
                         f"published {len(files_committed)} file(s) (stub commit sha={sha})")
    return {"sha": sha, "files": sorted(files_committed)}


def _restore_pristine_events(job: dict) -> None:
    """Write events.json back to exactly what it was before this job's
    first precompute() write, byte-for-byte -- avoids any risk of a
    load/dump round-trip silently reformatting unrelated entries (blank
    lines, single-line series blocks, etc.) that would make `git diff
    events.json` show spurious whitespace-only noise after reject()/
    unpublish()."""
    pristine = job.get("_pristine_events_text")
    if pristine is not None:
        config.EVENTS_PATH.write_text(pristine, encoding="utf-8")
    else:
        # Defensive fallback (should not happen if registry_written is True):
        # generically delete the key and re-dump.
        raw = json.loads(config.EVENTS_PATH.read_text(encoding="utf-8"))
        raw.pop(job["candidate"]["slug"], None)
        config.EVENTS_PATH.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
    config.reload_events()


def _cleanup_registry_and_staging(job: dict, log_step: str) -> None:
    """Shared cleanup: restore events.json to its pristine pre-job state (if
    this job wrote a stub) and remove the job's staging dirs. Does NOT touch
    `status` -- callers (reject(), and run_pipeline()'s failure handler) set
    that themselves, since a rejected job and an unexpectedly-failed job
    should both self-heal the same way but land in different terminal
    states."""
    job_id = job["job_id"]
    if job.get("registry_written"):
        _restore_pristine_events(job)
        job["registry_written"] = False
        JobStore.append_log(job_id, log_step, "info", "events.json restored to pristine pre-job state")

    staging = job.get("staging_dir") or {}
    for key in ("data", "plots"):
        d = staging.get(key)
        if d and os.path.isdir(d):
            shutil.rmtree(d, ignore_errors=True)


def reject(job_id: str) -> None:
    """If the job's stub was written to the real events.json, restore
    events.json to its pristine pre-job state (see _restore_pristine_events).
    Always removes the staging dirs. Sets status "rejected"."""
    job = JobStore.get_job(job_id)
    if job is None:
        return

    _cleanup_registry_and_staging(job, "reject")
    JobStore.set_status(job_id, "rejected")
    JobStore.append_log(job_id, "reject", "info", "job rejected, staging cleaned up")


def unpublish(job_id: str) -> None:
    """Only valid when status == "published": removes the slug from the
    real events.json (restored to its pristine pre-job state, same as
    reject()), removes its data/plots result files, calls the stub
    _commit_to_registry the same way publish() does, and sets status to
    "unpublished" (a distinct terminal state from "rejected" -- this event
    WAS live and is being taken down, vs. never having gone live)."""
    job = JobStore.get_job(job_id)
    if job is None:
        raise ValueError(f"unknown job_id {job_id}")
    if job["status"] != "published":
        raise ValueError(f"unpublish() requires status 'published', got {job['status']!r}")

    slug = job["candidate"]["slug"]

    if job.get("registry_written"):
        _restore_pristine_events(job)
        job["registry_written"] = False

    removed = []
    for pattern in (f"*_{slug}.json", f"*_{slug}.png"):
        for p in list(config.DATA_DIR.glob(pattern)) + list(config.PLOTS_DIR.glob(pattern)):
            p.unlink(missing_ok=True)
            removed.append(p.relative_to(config.BASE_DIR).as_posix())

    files_committed = {p: b"" for p in removed}
    files_committed["events.json"] = config.EVENTS_PATH.read_bytes()
    files_committed.update(_regen_static_api())
    sha = _commit_to_registry(files_committed, f"Unpublish event '{slug}'", job_id=job_id)

    JobStore.set_status(job_id, "unpublished")
    JobStore.append_log(job_id, "unpublish", "info",
                         f"unpublished, removed {len(removed)} result file(s) (stub commit sha={sha})")


def apply_override(job_id: str, overrides: dict) -> None:
    """Validates `overrides`' shape (reusing config.py's own
    _validate_overrides_block), merges it into the job's in-memory
    selection AND (if registry_written) into the real events.json's
    `overrides` block for this slug, calls config.reload_events(), then
    re-runs precompute() for the affected method(s) only. If the job was
    already "published", re-precompute is followed by a republish
    (publish()) instead of landing back at "awaiting_review".

    `overrides` shape matches events.json's own overrides block, e.g.
    {"synthetic_control": {"donors": [...]}} or {"did": {"control": "..."}}
    or {"causal_impact": {"covariates": [...]}} (any subset of the three).
    """
    job = JobStore.get_job(job_id)
    if job is None:
        raise ValueError(f"unknown job_id {job_id}")
    slug = job["candidate"]["slug"]

    config._validate_overrides_block(slug, overrides)

    affected_methods = []
    sc = overrides.get("synthetic_control")
    if sc and "donors" in sc:
        job["selection"]["sc_donors"]["selected"] = list(sc["donors"])
        affected_methods.append("synthetic-control")
    ci = overrides.get("causal_impact")
    if ci and "covariates" in ci:
        job["selection"]["ci_covariates"]["selected"] = list(ci["covariates"])
        affected_methods.append("causal-impact")
    did_ov = overrides.get("did")
    if did_ov and "control" in did_ov:
        job["selection"]["did_control"]["selected"] = did_ov["control"]
        affected_methods.append("did")

    if job.get("registry_written"):
        raw = json.loads(config.EVENTS_PATH.read_text(encoding="utf-8"))
        if slug in raw:
            existing_overrides = raw[slug].get("overrides", {})
            for k, v in overrides.items():
                merged = dict(existing_overrides.get(k, {}))
                merged.update(v)
                existing_overrides[k] = merged
            raw[slug]["overrides"] = existing_overrides
            config.EVENTS_PATH.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
            config.reload_events()

    JobStore.append_log(job_id, "apply_override", "info",
                         f"override applied: {overrides}; re-running precompute for {affected_methods or 'nothing (no recognized keys)'}")

    was_published = job["status"] == "published"
    precompute(job_id, methods=affected_methods or None)

    if was_published:
        publish(job_id)
    else:
        JobStore.set_status(job_id, "awaiting_review")
