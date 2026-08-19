"""
api/main.py
-----------
FastAPI backend for the Clivo AI Launch Impact Study.

Spec routes (all under /api prefix):
  GET /api/health
  GET /api/results/{method}/{launch}
  GET /api/signals/{product}/{signal}
  GET /api/summary

Extra routes (beyond spec):
  GET /api/plots/{method}/{launch}   -- PNG diagnostic plot
  POST /api/query                    -- LightRAG RAG query

Run:
  venv\\Scripts\\uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
"""

import json
import logging
import shutil
import sys
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

import config
from api.launchpad_routes import launchpad_router

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

BASE_DIR   = config.BASE_DIR   # Clivo-AI-Launch-Impact-Study
DATA_DIR   = config.DATA_DIR
PLOTS_DIR  = config.PLOTS_DIR
CORPUS_DIR = config.CORPUS_DIR

_corpus = None
if CORPUS_DIR.exists():
    if str(CORPUS_DIR) not in sys.path:
        sys.path.insert(0, str(CORPUS_DIR))
    try:
        import corpus as _corpus  # type: ignore
    except Exception as exc:
        logger.warning("corpus import failed: %s", exc)
else:
    logger.warning("CORPUS_DIR %s does not exist -- /api/query will return 503", CORPUS_DIR)

# ---------------------------------------------------------------------------
# Data registries
# ---------------------------------------------------------------------------

# slug → (data_source, term_in_csv, launch_date_or_None)
# Derived from config.PRODUCTS (source, term, launch_slug) by resolving each
# launch_slug to its date string via config.launch_date() -- keeps this
# endpoint's response shape (a YYYY-MM-DD string or null) unchanged.
PRODUCTS: dict[str, tuple[str, str, str | None]] = {
    slug: (source, term, config.launch_date(launch_slug))
    for slug, (source, term, launch_slug) in config.PRODUCTS.items()
}

SIGNAL_SOURCES: dict[str, dict] = {
    "github": {
        "file":       "github.csv",
        "term_col":   "repo",
        "date_col":   "week",
        "value_cols": ["forks_added"],
        "freq":       "weekly",
    },
    "trends": {
        "file":       "trends.csv",
        "term_col":   "term",
        "date_col":   "week",
        "value_cols": ["interest"],
        "freq":       "monthly",   # rows are on the 1st; launch may be mid-month
    },
    "hn": {
        "file":       "hn.csv",
        "term_col":   "term",
        "date_col":   "week",
        "value_cols": ["post_count"],
        "freq":       "weekly",
    },
}

# Spec result slugs → per-launch JSON filename prefixes.
# Full filename is f"{prefix}_{launch}.json" for launch in config.LAUNCHES.
RESULT_FILE_PREFIXES: dict[str, str] = {
    "did":               "did_results",
    "causal-impact":     "causal_impact_results",
    "synthetic-control": "synthetic_control_results",
}

# Plot slugs → per-launch PNG filename prefixes (extra endpoint, not in spec).
# Full filename is f"{prefix}_{launch}.png" for launch in config.LAUNCHES.
PLOT_FILE_PREFIXES: dict[str, str] = {
    "did":               "did",
    "causal-impact":     "causal_impact",
    "synthetic-control": "synthetic_control",
}

# Canonical default launch per method, used only by /api/summary so its
# output shape/content stays what it has always been (one row per method,
# each pinned to the launch that method's headline result has always used).
SUMMARY_DEFAULT_LAUNCH: dict[str, str] = {
    "did":               "claude-opus-4",
    "causal-impact":     "gpt-5",
    "synthetic-control": "gemini-3-pro",
}

DEFAULT_WORKSPACE = "p2_incrementality"

# ---------------------------------------------------------------------------
# App + router
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Launchpad job state (launchpad.JobStore._jobs) is in-memory and does
    # NOT survive a process restart, so any data/_pending/{job_id}/ or
    # plots/_pending/{job_id}/ staging directory still on disk from before a
    # restart is definitionally orphaned (its owning job record is gone).
    # collect_candidate() (launchpad.py) recreates these dirs itself via
    # mkdir(parents=True, exist_ok=True) the next time a job needs them, so
    # this only needs to remove them, not recreate them empty.
    shutil.rmtree(config.DATA_DIR / "_pending", ignore_errors=True)
    shutil.rmtree(config.PLOTS_DIR / "_pending", ignore_errors=True)
    yield


app = FastAPI(
    title="Clivo AI Launch Impact API",
    description=(
        "Causal inference results and LightRAG query interface "
        "for the AI Launch Impact Study."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

api = APIRouter(prefix="/api")

# ---------------------------------------------------------------------------
# /api/health
# ---------------------------------------------------------------------------


@api.get("/health", tags=["meta"])
async def health():
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}


# ---------------------------------------------------------------------------
# /api/results/{method}/{launch}
# ---------------------------------------------------------------------------


@api.get("/results/{method}/{launch}", tags=["results"])
async def get_results(method: str, launch: str):
    """
    Return the full JSON output for a causal model run against one launch event.

    - **method**: did | causal-impact | synthetic-control
    - **launch**: claude-opus-4 | gpt-5 | gemini-3-pro
    """
    if method not in RESULT_FILE_PREFIXES:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown method '{method}'. Valid: {sorted(RESULT_FILE_PREFIXES)}",
        )
    if launch not in config.LAUNCHES:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown launch '{launch}'. Valid: {sorted(config.LAUNCHES)}",
        )
    path = DATA_DIR / f"{RESULT_FILE_PREFIXES[method]}_{launch}.json"
    if not path.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Results not found for '{method}'/'{launch}'. Run the analysis script first.",
        )
    with open(path, encoding="utf-8") as f:
        return JSONResponse(content=json.load(f))


# ---------------------------------------------------------------------------
# /api/signals/{product}/{signal}
# ---------------------------------------------------------------------------


def _event_label(week: pd.Timestamp, launch_date: str | None, freq: str = "weekly") -> str | None:
    if launch_date is None:
        return None
    ld = pd.Timestamp(launch_date)

    if freq == "monthly":
        # rows land on the 1st; match by year-month
        if week.year == ld.year and week.month == ld.month:
            return "launch_month"
        diff_months = (week.year - ld.year) * 12 + (week.month - ld.month)
        if -4 <= diff_months < 0:
            return f"pre_launch_{abs(diff_months)}m"
        if 1 <= diff_months <= 9:
            return f"post_launch_{diff_months}m"
        return None

    # weekly
    diff = (week - ld).days
    if 0 <= diff < 7:
        return "launch_week"
    if -28 <= diff < 0:
        return f"pre_launch_{abs(diff) // 7 + 1}w"
    if 0 < diff <= 84:
        return f"post_launch_{diff // 7 + 1}w"
    return None


@api.get("/signals/{product}/{signal}", tags=["signals"])
async def get_signals(product: str, signal: str):
    """
    Return time-series data with launch event markers for a product + signal pair.

    - **product**: anthropic-sdk | mistralai-client | chatgpt | claude-ai |
                   gemini-ai | gemini | claude | gpt-5 | llama | mistral | deepseek
    - **signal**: github | trends | hn  (must match the product's data source)

    Each row includes `week`, all value columns for that signal, and an
    optional `event` label (launch_week | pre_launch_Nw | post_launch_Nw | null).
    """
    if product not in PRODUCTS:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown product '{product}'. Valid: {sorted(PRODUCTS)}",
        )
    source, term, launch_date = PRODUCTS[product]
    if signal != source:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Product '{product}' uses signal source '{source}', "
                f"not '{signal}'. Try /api/signals/{product}/{source}"
            ),
        )
    if signal not in SIGNAL_SOURCES:
        raise HTTPException(status_code=404, detail=f"Unknown signal '{signal}'")

    src       = SIGNAL_SOURCES[signal]
    csv_path  = DATA_DIR / src["file"]
    if not csv_path.exists():
        raise HTTPException(status_code=404, detail=f"Data file {src['file']} not found.")

    df = pd.read_csv(csv_path, parse_dates=[src["date_col"]])
    df = df[df[src["term_col"]] == term].sort_values(src["date_col"])

    if df.empty:
        raise HTTPException(status_code=404, detail=f"No data for '{term}' in {src['file']}.")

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

    return {
        "product":     product,
        "signal":      signal,
        "term":        term,
        "launch_date": launch_date,
        "series":      rows,
    }


# ---------------------------------------------------------------------------
# /api/events
# ---------------------------------------------------------------------------

# method slug -> the events.json series source it needs to be offered at all.
EVENT_METHOD_SOURCE: dict[str, str] = {
    "did":               "github",
    "causal-impact":     "trends",
    "synthetic-control":  "hn",
}


@api.get("/events", tags=["meta"])
async def get_events():
    """
    Return every configured event in the registry (events.json) -- both the
    real, fully-backed launches and any name+date-only stub awaiting a data
    backfill -- with a per-method boolean availability flag.

    A method is available for an event only if BOTH (a) the event has that
    method's required series configured in events.json, AND (b) the
    precomputed results file for that method/event actually exists on disk
    -- so a registry entry that's been added but not yet backfilled never
    appears as selectable.
    """
    events = []
    for slug, entry in config.EVENTS.items():
        if "date" not in entry:
            continue  # evergreen registry product (donor/covariate/control candidate), not a launch event
        series = entry.get("series") or {}
        availability = {}
        for method, source in EVENT_METHOD_SOURCE.items():
            has_series = source in series
            result_path = DATA_DIR / f"{RESULT_FILE_PREFIXES[method]}_{slug}.json"
            availability[method] = bool(has_series and result_path.exists())
        events.append({
            "slug":         slug,
            "name":         entry["name"],
            "date":         entry["date"],
            "availability": availability,
        })

    events.sort(key=lambda e: e["date"])
    return {"n_events": len(events), "events": events}


# ---------------------------------------------------------------------------
# /api/summary
# ---------------------------------------------------------------------------


def _load_json(filename: str) -> dict | None:
    path = DATA_DIR / filename
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@api.get("/summary", tags=["summary"])
async def get_summary():
    """
    Ranked table of lift estimates across all launches and signals.

    Rows are sorted by absolute lift size (largest first).
    Each row includes significance, durability, and the 95% CI where available.
    """
    entries = []

    # DiD — GitHub Forks (Claude Opus 4)
    did = _load_json(f"did_results_{SUMMARY_DEFAULT_LAUNCH['did']}.json")
    if did:
        entries.append({
            "launch":      config.LAUNCHES["claude-opus-4"]["name"],
            "launch_date": did["launch_date"],
            "method":      "DiD",
            "signal":      "GitHub Forks",
            "metric":      "forks_added/week",
            "lift":        did["did_estimate"],
            "ci_95":       did["ci_95"],
            "p_value":     did["p_value"],
            "significant": did["significant"],
            "durable":     did["durable_lift"]["durable"],
        })

    # CausalImpact — Google Trends (GPT-5)
    ci = _load_json(f"causal_impact_results_{SUMMARY_DEFAULT_LAUNCH['causal-impact']}.json")
    if ci:
        entries.append({
            "launch":      config.LAUNCHES["gpt-5"]["name"],
            "launch_date": ci["launch_date"],
            "method":      "CausalImpact (First-Diff OLS)",
            "signal":      "Google Trends interest",
            "metric":      "index points (0-100)",
            "lift":        ci["mean_effect"],
            "ci_95":       ci["ci_95"],
            "p_value":     None,
            "significant": ci["significant"],
            "durable":     ci["durable"],
            "model_quality_pass": ci["model_quality"]["r2_pass"],
        })

    # Synthetic Control — HN Posts (Gemini 3 Pro)
    sc = _load_json(f"synthetic_control_results_{SUMMARY_DEFAULT_LAUNCH['synthetic-control']}.json")
    if sc:
        entries.append({
            "launch":      config.LAUNCHES["gemini-3-pro"]["name"],
            "launch_date": sc["launch_date"],
            "method":      "Synthetic Control",
            "signal":      "HN Posts",
            "metric":      "posts/week",
            "lift":        sc["mean_post_gap"],
            "ci_95":       None,
            "p_value":     sc["permutation_p"],
            "significant": sc.get("verdict") == "durable",
            "durable":     sc["durable"],
            "verdict":     sc.get("verdict"),
            "mspe_pass":   sc.get("mspe_pass"),
        })

    # Sort by absolute lift, largest first
    entries.sort(key=lambda e: abs(e["lift"]), reverse=True)

    for i, e in enumerate(entries, start=1):
        e["rank_by_lift"] = i

    # Durability ranking (durable first, then by absolute lift within group)
    durable_entries    = [e for e in entries if e["durable"]]
    nondurable_entries = [e for e in entries if not e["durable"]]
    for i, e in enumerate(durable_entries + nondurable_entries, start=1):
        e["rank_by_durability"] = i

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "n_launches":   len(entries),
        "launches":     entries,
    }


# ---------------------------------------------------------------------------
# Extra: /api/plots/{method}/{launch}  (beyond spec)
# ---------------------------------------------------------------------------


@api.get("/plots/{method}/{launch}", tags=["plots"])
async def get_plot(method: str, launch: str):
    """Serve the PNG diagnostic plot for a causal model run against one launch
    event (extra endpoint, not in spec)."""
    if method not in PLOT_FILE_PREFIXES:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown method '{method}'. Valid: {sorted(PLOT_FILE_PREFIXES)}",
        )
    if launch not in config.LAUNCHES:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown launch '{launch}'. Valid: {sorted(config.LAUNCHES)}",
        )
    path = PLOTS_DIR / f"{PLOT_FILE_PREFIXES[method]}_{launch}.png"
    if not path.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Plot not found for '{method}'/'{launch}'. Run the analysis script first.",
        )
    return FileResponse(str(path), media_type="image/png")


# ---------------------------------------------------------------------------
# Extra: /api/query  (beyond spec — LightRAG)
# ---------------------------------------------------------------------------


class QueryRequest(BaseModel):
    question: str
    workspace: str = DEFAULT_WORKSPACE
    mode: str = "auto"


class QueryResponse(BaseModel):
    answer: str
    workspace: str
    mode: str


@api.post("/query", response_model=QueryResponse, tags=["rag"])
async def rag_query(req: QueryRequest):
    """
    Query the LightRAG corpus (extra endpoint, not in spec).

    - **question**: natural-language question about the study data
    - **workspace**: LightRAG workspace (default: p2_incrementality)
    - **mode**: naive | local | global | hybrid | auto
    """
    if _corpus is None:
        raise HTTPException(status_code=503, detail="LightRAG corpus not available in this environment.")
    if not req.question.strip():
        raise HTTPException(status_code=422, detail="question must not be empty")
    try:
        answer = await _corpus.query(
            req.question,
            workspace=req.workspace,
            mode=req.mode,
        )
        return QueryResponse(answer=answer, workspace=req.workspace, mode=req.mode)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


# ---------------------------------------------------------------------------
# Mount router
# ---------------------------------------------------------------------------

app.include_router(api)
app.include_router(launchpad_router)
