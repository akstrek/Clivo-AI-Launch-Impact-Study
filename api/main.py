"""
api/main.py
-----------
FastAPI backend for the Clivo AI Launch Impact Study.

Spec routes (all under /api prefix):
  GET /api/health
  GET /api/results/did
  GET /api/results/causal-impact
  GET /api/results/synthetic-control
  GET /api/signals/{product}/{signal}
  GET /api/summary

Extra routes (beyond spec):
  GET /api/plots/{method}       -- PNG diagnostic plot
  POST /api/query               -- LightRAG RAG query

Run:
  venv\\Scripts\\uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
"""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

BASE_DIR   = Path(__file__).resolve().parents[1]   # Clivo-AI-Launch-Impact-Study
DATA_DIR   = BASE_DIR / "data"
PLOTS_DIR  = BASE_DIR / "plots"
CORPUS_DIR = BASE_DIR.parent / "lightrag-corpus"

_corpus = None
if CORPUS_DIR.exists():
    if str(CORPUS_DIR) not in sys.path:
        sys.path.insert(0, str(CORPUS_DIR))
    try:
        import corpus as _corpus  # type: ignore
    except Exception:
        pass

# ---------------------------------------------------------------------------
# Data registries
# ---------------------------------------------------------------------------

# slug → (data_source, term_in_csv, launch_date_or_None)
PRODUCTS: dict[str, tuple[str, str, str | None]] = {
    "anthropic-sdk":    ("github", "anthropics/anthropic-sdk-python", "2025-05-22"),
    "mistralai-client": ("github", "mistralai/client-python",         None),
    "chatgpt":          ("trends", "ChatGPT",   "2025-08-07"),
    "claude-ai":        ("trends", "Claude AI", "2025-05-22"),
    "gemini-ai":        ("trends", "Gemini AI", "2025-11-18"),
    "gemini":           ("hn",     "Gemini",    "2025-11-18"),
    "claude":           ("hn",     "Claude",    "2025-05-22"),
    "gpt-5":            ("hn",     "GPT-5",     "2025-08-07"),
    "llama":            ("hn",     "Llama",     None),
    "mistral":          ("hn",     "Mistral",   None),
    "deepseek":         ("hn",     "DeepSeek",  None),
}

SIGNAL_SOURCES: dict[str, dict] = {
    "github": {
        "file":       "github.csv",
        "term_col":   "repo",
        "date_col":   "week",
        "value_cols": ["stars_added", "forks_added"],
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

# Spec result slugs → JSON filenames
RESULT_FILES: dict[str, str] = {
    "did":               "did_results.json",
    "causal-impact":     "causal_impact_results.json",
    "synthetic-control": "synthetic_control_results.json",
}

# Plot slugs → PNG filenames (extra endpoint, not in spec)
PLOT_FILES: dict[str, str] = {
    "did":               "did.png",
    "causal-impact":     "causal_impact.png",
    "synthetic-control": "synthetic_control.png",
}

DEFAULT_WORKSPACE = "p2_incrementality"

# ---------------------------------------------------------------------------
# App + router
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Clivo AI Launch Impact API",
    description=(
        "Causal inference results and LightRAG query interface "
        "for the AI Launch Impact Study."
    ),
    version="1.0.0",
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
# /api/results/{method}
# ---------------------------------------------------------------------------


@api.get("/results/{method}", tags=["results"])
async def get_results(method: str):
    """
    Return the full JSON output for a causal model run.

    Valid methods: **did** | **causal-impact** | **synthetic-control**
    """
    if method not in RESULT_FILES:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown method '{method}'. Valid: {sorted(RESULT_FILES)}",
        )
    path = DATA_DIR / RESULT_FILES[method]
    if not path.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Results not found for '{method}'. Run the analysis script first.",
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

    # DiD — GitHub Stars (Claude Opus 4)
    did = _load_json("did_results.json")
    if did:
        entries.append({
            "launch":      "Claude Opus 4",
            "launch_date": did["launch_date"],
            "method":      "DiD",
            "signal":      "GitHub Stars",
            "metric":      "stars_added/week",
            "lift":        did["did_estimate"],
            "ci_95":       did["ci_95"],
            "p_value":     did["p_value"],
            "significant": did["significant"],
            "durable":     did["durable_lift"]["durable"],
        })

    # CausalImpact — Google Trends (GPT-5)
    ci = _load_json("causal_impact_results.json")
    if ci:
        entries.append({
            "launch":      "GPT-5",
            "launch_date": ci["launch_date"],
            "method":      "CausalImpact (First-Diff OLS)",
            "signal":      "Google Trends interest",
            "metric":      "index points (0-100)",
            "lift":        ci["mean_effect"],
            "ci_95":       ci["ci_95"],
            "p_value":     None,
            "significant": ci["significant"],
            "durable":     ci["durable"],
        })

    # Synthetic Control — HN Posts (Gemini 3 Pro)
    sc = _load_json("synthetic_control_results.json")
    if sc:
        entries.append({
            "launch":      "Gemini 3 Pro",
            "launch_date": sc["launch_date"],
            "method":      "Synthetic Control",
            "signal":      "HN Posts",
            "metric":      "posts/week",
            "lift":        sc["mean_post_gap"],
            "ci_95":       None,
            "p_value":     sc["permutation_p"],
            "significant": sc["top_ranked"],
            "durable":     sc["durable"],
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
# Extra: /api/plots/{method}  (beyond spec)
# ---------------------------------------------------------------------------


@api.get("/plots/{method}", tags=["plots"])
async def get_plot(method: str):
    """Serve the PNG diagnostic plot for a causal model (extra endpoint, not in spec)."""
    if method not in PLOT_FILES:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown method '{method}'. Valid: {sorted(PLOT_FILES)}",
        )
    path = PLOTS_DIR / PLOT_FILES[method]
    if not path.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Plot not found for '{method}'. Run the analysis script first.",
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
