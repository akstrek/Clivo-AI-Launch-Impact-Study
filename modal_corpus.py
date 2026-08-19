"""
modal_corpus.py
---------------
Modal app — Research Corpus Explorer for the AI Launch Impact Study.

One web endpoint:
  POST /search -- filtered semantic search + deterministic tag-based
                  "related documents" (same launch_event / signal_source) +
                  a best-effort 1-sentence LLM summary. No knowledge-graph
                  traversal: the LightRAG entity graph was found to be
                  empty (merge stage silently stalled on OpenRouter
                  free-tier rate limits) and, separately, graph-RAG is the
                  wrong tool for a corpus this size -- the FILTER_KEYWORDS
                  metadata below is already better ground truth than an LLM
                  graph could rediscover. Related documents are computed
                  purely from that metadata, with zero LLM calls.

Deploy:
  modal deploy modal_corpus.py

Serve locally (hot-reload):
  modal serve modal_corpus.py

Required Modal secrets (create once):
  modal secret create clivo-supabase \\
    SUPABASE_URL=https://<your-project-ref>.supabase.co \\ 
    SUPABASE_PORT=5432 \\
    SUPABASE_USER=postgres \\
    SUPABASE_PASSWORD=<your-db-password> \\ 
    SUPABASE_DB=postgres

  modal secret create clivo-openrouter \\
    OPENROUTER_API_KEY=<your-openrouter-key>

  modal secret create clivo-llm-config \\
    LLM_PROVIDER=openrouter \\
    LLM_MODEL=nvidia/nemotron-3-super-120b-a12b:free \\
    EMBEDDING_MODEL=nvidia/nemotron-3-embed-1b:free
"""

import asyncio
import os
import re
import sys
from functools import partial
from pathlib import Path

import modal
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# ---------------------------------------------------------------------------
# Modal infrastructure
# ---------------------------------------------------------------------------

CORPUS_MOUNT_PATH = "/app/lightrag-corpus"
STORAGE_PATH      = "/app/rag-storage"

# Bake lightrag-corpus code into the image (secrets stay out via Modal secrets)
_corpus_local = Path(__file__).parent.parent / "lightrag-corpus"

def _ignore_corpus(p: Path) -> bool:
    return any(part in ("venv", ".git", "__pycache__", "storage") for part in p.parts) \
           or p.suffix in (".pyc",) or p.name == ".env"

image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install(
        "lightrag-hku>=1.4",
        "asyncpg",
        "openai>=1.0",
        "httpx",
        "python-dotenv",
        "networkx",
        "numpy",
        "fastapi",
        "google-genai",
    )
    .add_local_dir(
        local_path=str(_corpus_local),
        remote_path=CORPUS_MOUNT_PATH,
        copy=True,
        ignore=_ignore_corpus,
    )
)

# Persistent volume keeps NetworkX graph across cold starts
vol = modal.Volume.from_name("clivo-corpus-storage", create_if_missing=True)

secrets = [
    modal.Secret.from_name("clivo-supabase"),
    modal.Secret.from_name("clivo-openrouter"),
    modal.Secret.from_name("clivo-llm-config"),
]

app = modal.App("clivo-corpus-explorer")

# ---------------------------------------------------------------------------
# FastAPI sub-app (mounted via @modal.asgi_app)
# ---------------------------------------------------------------------------

web_app = FastAPI(
    title="Clivo Corpus Explorer",
    description="Filtered semantic search with deterministic related-document grouping over the AI Launch Impact corpus.",
    version="1.0.0",
)

web_app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["POST"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Filter keyword registry
# Maps filter values → keywords that must appear in a matching chunk
#
# The launch_event keys below (gpt-5, claude-opus-4, gemini-3-pro) are
# intentionally duplicated from config.py's LAUNCHES keys, not imported from
# it. This file is deployed standalone to a remote Modal container via
# `modal deploy modal_corpus.py`; importing local config.py there would
# require `image.add_local_python_source("config")` plus a redeploy, which
# is out of scope here (see tests/test_modal_config_consistency.py, which
# asserts FILTER_KEYWORDS["launch_event"]'s keys still match config.LAUNCHES'
# keys so this duplication can't silently drift).
# ---------------------------------------------------------------------------

FILTER_KEYWORDS: dict[str, dict[str, list[str]]] = {
    "launch_event": {
        "gpt-5":        ["GPT-5", "gpt5", "OpenAI", "ChatGPT", "GPT5"],
        "claude-opus-4":["Claude Opus 4", "Claude", "Anthropic", "anthropic-sdk"],
        "gemini-3-pro": ["Gemini 3 Pro", "Gemini", "Google", "google-gemini"],
    },
    "signal_source": {
        "github": ["github", "GitHub", "forks", "repository", "forks_added"],
        "trends": ["Google Trends", "search interest", "interest index", "interest="],
        "hn":     ["Hacker News", "HN", "story count", "post_count", "hn_story"],
        "web":    ["article", "blog", "news", "crawl", "web"],
    },
    "time_window": {
        "pre_launch": [
            "pre-launch", "pre_launch", "LAUNCH WEEK",
            "pre-launch 1w", "pre-launch 2w", "pre-launch 3w", "pre-launch 4w",
            "pre_launch_1w", "pre_launch_2w", "pre_launch_3w", "pre_launch_4w",
        ],
        "post_launch_4w": [
            "post-launch +1", "post-launch +2", "post-launch +3", "post-launch +4",
            "post_launch_1w", "post_launch_2w", "post_launch_3w", "post_launch_4w",
            "post_launch_1m", "post_launch_2m", "post_launch_3m", "post_launch_4m",
        ],
        "post_launch_12w": [
            "post-launch +5", "post-launch +6", "post-launch +7", "post-launch +8",
            "post-launch +9", "post-launch +10", "post-launch +11", "post-launch +12",
            "post_launch_5w", "post_launch_6w", "post_launch_7w", "post_launch_8w",
            "post_launch_9w", "post_launch_10w", "post_launch_11w", "post_launch_12w",
            "post_launch_5m", "post_launch_6m", "post_launch_7m", "post_launch_8m",
        ],
    },
    "sentiment": {
        "positive": ["surge", "spike", "durable", "significant lift", "growth", "increase", "top-ranked"],
        "negative": ["decline", "drop", "fall", "decrease", "fade", "collapse", "not significant", "WARN"],
        "neutral":  ["stable", "flat", "unchanged", "no significant", "baseline", "PASS"],
    },
}


def _matches_filters(text: str, filters: dict) -> bool:
    text_lower = text.lower()
    for fkey, fval in filters.items():
        if fval is None:
            continue
        kw_group = FILTER_KEYWORDS.get(fkey, {}).get(fval, [])
        if kw_group and not any(kw.lower() in text_lower for kw in kw_group):
            return False
    return True


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

LAUNCH_EVENT_LABELS = {
    "gpt-5":         "GPT-5",
    "claude-opus-4": "Claude Opus 4",
    "gemini-3-pro":  "Gemini 3 Pro",
}


def _infer_source(text: str) -> str:
    t = text.lower()
    if any(k in t for k in ("github", "forks_added", "repository")):
        return "github"
    if any(k in t for k in ("google trends", "interest index", "interest=")):
        return "trends"
    if any(k in t for k in ("hacker news", "post_count", "hn_story")):
        return "hn"
    return "web"


_LABEL_TO_SLUG = {label.lower(): slug for slug, label in LAUNCH_EVENT_LABELS.items()}
_KEY_LAUNCH_EVENT_RE = re.compile(r"key launch event:\s*(.+?)\s+launch on", re.IGNORECASE)


def _infer_launch_event(text: str) -> str | None:
    """Every corpus document carries an authoritative header line, e.g.
    "Key launch event: GPT-5 launch on 2025-08-07" -- parse that first.
    This matters because a whole-body keyword scan is NOT reliable here:
    e.g. the "Gemini AI" Trends report's own methodology text says "all
    three AI terms (ChatGPT, Claude AI, Gemini AI) were fetched in a single
    batch", so a naive scan for "gpt-5"'s keyword "ChatGPT" would
    misclassify a Gemini document as gpt-5 (caught via real-data testing,
    not the mocked test fixture). Falls back to the keyword scan only for
    a document that lacks the header line for some reason. Returns None
    (rather than a default) when no launch is detected -- some documents
    (e.g. donor-only products like Llama/Mistral/DeepSeek) genuinely have
    no associated launch, and that's a real, common case, not an error."""
    m = _KEY_LAUNCH_EVENT_RE.search(text)
    if m:
        slug = _LABEL_TO_SLUG.get(m.group(1).strip().lower())
        if slug:
            return slug

    t = text.lower()
    for slug, keywords in FILTER_KEYWORDS["launch_event"].items():
        if any(kw.lower() in t for kw in keywords):
            return slug
    return None


def _infer_date(text: str) -> str | None:
    m = re.search(r"(\d{4}-\d{2}-\d{2})", text)
    return m.group(1) if m else None


def _relevance_score(chunk: dict) -> float:
    # LightRAG vector stores return distance (lower = better) or score (higher = better)
    if "distance" in chunk:
        return round(max(0.0, 1.0 - float(chunk["distance"])), 4)
    if "score" in chunk:
        return round(float(chunk["score"]), 4)
    return 0.5


# ---------------------------------------------------------------------------
# LightRAG initializer
# ---------------------------------------------------------------------------

_rag_cache: dict = {}
_rag_lock = asyncio.Lock()


async def _get_rag(workspace: str = "p2_incrementality"):
    global _rag_cache
    async with _rag_lock:
        if workspace in _rag_cache:
            return _rag_cache[workspace]

        # Set Postgres env vars from Modal secrets (already in os.environ via secret injection)
        supabase_url = os.environ.get("SUPABASE_URL", "localhost")
        for prefix in ("https://", "http://"):
            if supabase_url.startswith(prefix):
                supabase_url = supabase_url[len(prefix):]

        os.environ.setdefault("POSTGRES_HOST",     supabase_url)
        os.environ.setdefault("POSTGRES_PORT",     os.environ.get("SUPABASE_PORT", "5432"))
        os.environ.setdefault("POSTGRES_USER",     os.environ.get("SUPABASE_USER", "postgres"))
        os.environ.setdefault("POSTGRES_PASSWORD", os.environ.get("SUPABASE_PASSWORD", ""))
        os.environ.setdefault("POSTGRES_DATABASE", os.environ.get("SUPABASE_DB", "postgres"))

        # Import LightRAG and provider helpers from the mounted corpus code
        if CORPUS_MOUNT_PATH not in sys.path:
            sys.path.insert(0, CORPUS_MOUNT_PATH)

        from lightrag import LightRAG
        from lightrag.base import EmbeddingFunc

        provider        = os.environ.get("LLM_PROVIDER",    "openrouter")
        llm_model       = os.environ.get("LLM_MODEL",        "nvidia/nemotron-3-super-120b-a12b:free")
        embedding_model = os.environ.get("EMBEDDING_MODEL",  "nvidia/llama-nemotron-embed-vl-1b-v2:free")

        from config.llm import get_llm_response, get_embedding

        async def _llm_func(prompt, system_prompt=None, history_messages=[], **kwargs) -> str:
            return await asyncio.to_thread(get_llm_response, prompt, system_prompt)

        _model_slug = embedding_model.split("/")[-1].split(":")[0].replace("-", "_").replace(".", "_")

        async def _embed_func(texts: list[str]):
            import numpy as np
            results = await asyncio.gather(*[asyncio.to_thread(get_embedding, t) for t in texts])
            return np.array(results)

        embedding_func = EmbeddingFunc(
            embedding_dim=1536,
            max_token_size=2048,
            model_name=_model_slug,
            func=_embed_func,
        )

        rag = LightRAG(
            working_dir=STORAGE_PATH,
            kv_storage="PGKVStorage",
            vector_storage="PGVectorStorage",
            graph_storage="NetworkXStorage",
            doc_status_storage="PGDocStatusStorage",
            workspace=workspace,
            llm_model_func=_llm_func,
            embedding_func=embedding_func,
            llm_model_max_async=1,
        )
        await rag.initialize_storages()
        _rag_cache[workspace] = rag
        return rag


# ---------------------------------------------------------------------------
# Corpus catalog — a lightweight, in-memory snapshot of every chunk in the
# corpus (only ~22 chunks total), used to compute "related documents" by
# shared launch_event / signal_source, plus corpus-wide facet counts.
#
# Built once per warm container from a direct SQL scan of the chunks table
# (bypasses PGVectorStorage.query()'s cosine-similarity threshold entirely,
# so it deterministically captures every chunk rather than only those
# similar enough to some broad query text) and cached at module scope, so
# repeat requests within a warm container cost nothing.
# ---------------------------------------------------------------------------

_catalog_cache: dict[str, list[dict]] = {}

SIGNAL_SOURCE_LABELS = {
    "github": "GitHub",
    "trends": "Google Trends",
    "hn":     "Hacker News",
    "web":    "Web",
}


async def _get_catalog(rag, workspace: str) -> list[dict]:
    """Full-corpus catalog: [{id, excerpt, source, launch_event, date}, ...].
    Falls back to an empty list on any failure -- related-doc groups just
    degrade to empty/omitted, search results are never blocked on this."""
    if workspace in _catalog_cache:
        return _catalog_cache[workspace]

    catalog: list[dict] = []
    try:
        vdb = rag.chunks_vdb
        sql = f"SELECT id, content, file_path FROM {vdb.table_name} WHERE workspace = $1"
        rows = await vdb.db.query(sql, params=[vdb.workspace], multirows=True)
        for row in rows or []:
            content = row.get("content") or ""
            catalog.append({
                "id":           row.get("id", ""),
                "excerpt":      content[:200].strip(),
                "source":       _infer_source(content),
                "launch_event": _infer_launch_event(content),
                "date":         _infer_date(content),
            })
    except Exception:
        catalog = []

    _catalog_cache[workspace] = catalog
    return catalog


def _related_groups(chunk_id: str, source: str, launch_event: str | None, catalog: list[dict]) -> dict:
    """Group other catalog entries sharing this result's launch_event and/or
    signal_source, excluding the result itself. A group is omitted entirely
    when there are no peers; each group's items are capped to 4 with `total`
    carrying the full count so the frontend can render "+N more"."""
    groups: dict[str, dict] = {}

    if launch_event:
        peers = [c for c in catalog if c["id"] != chunk_id and c["launch_event"] == launch_event]
        if peers:
            groups["same_launch_event"] = {
                "value": launch_event,
                "label": f"Same launch: {LAUNCH_EVENT_LABELS.get(launch_event, launch_event)}",
                "total": len(peers),
                "items": [
                    {"excerpt": p["excerpt"], "source": p["source"], "date": p["date"]}
                    for p in peers[:4]
                ],
            }

    if source:
        peers = [c for c in catalog if c["id"] != chunk_id and c["source"] == source]
        if peers:
            groups["same_signal_source"] = {
                "value": source,
                "label": f"Same source: {SIGNAL_SOURCE_LABELS.get(source, source)}",
                "total": len(peers),
                "items": [
                    {"excerpt": p["excerpt"], "source": p["source"], "date": p["date"]}
                    for p in peers[:4]
                ],
            }

    return groups


def _facet_counts(catalog: list[dict]) -> dict:
    """Corpus-wide counts per launch_event / signal_source value, over the
    FULL catalog (not the current result set) -- lets the frontend render
    static facet counts like "GitHub (6)" in the filter sidebar."""
    launch_counts: dict[str, int] = {}
    source_counts: dict[str, int] = {}
    for c in catalog:
        if c["launch_event"]:
            launch_counts[c["launch_event"]] = launch_counts.get(c["launch_event"], 0) + 1
        if c["source"]:
            source_counts[c["source"]] = source_counts.get(c["source"], 0) + 1
    return {"launch_event": launch_counts, "signal_source": source_counts}


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class Filters(BaseModel):
    launch_event:  str | None = None   # "gpt-5" | "claude-opus-4" | "gemini-3-pro"
    signal_source: str | None = None   # "github" | "trends" | "hn" | "web"
    time_window:   str | None = None   # "pre_launch" | "post_launch_4w" | "post_launch_12w"
    sentiment:     str | None = None   # "positive" | "negative" | "neutral"


class SearchRequest(BaseModel):
    query:   str
    filters: Filters = Filters()


# ---------------------------------------------------------------------------
# POST /search
# ---------------------------------------------------------------------------

@web_app.post("/search")
async def search(body: SearchRequest) -> dict:
    """
    Filtered semantic search over the LightRAG corpus.

    Returns up to 10 matching chunks (post-filter). Each result carries a
    deterministic `related` field grouping other corpus documents that share
    its inferred launch_event and/or signal_source (no LLM, no graph
    traversal — see _related_groups). Also returns a best-effort 1-sentence
    LLM summary (null if the free-tier daily quota is exhausted) and
    corpus-wide facet counts. Never blocks results on LLM failure.
    """
    query = body.query.strip()
    if not query:
        return {"results": [], "summary": None, "total_matches": 0, "facet_counts": {}}

    workspace = "p2_incrementality"
    rag       = await _get_rag(workspace)
    filters   = body.filters.model_dump()
    catalog   = await _get_catalog(rag, workspace)

    # -- Vector search: top-20 candidates
    raw_chunks = await rag.chunks_vdb.query(query, top_k=20)

    # -- Post-filter + build result list
    results = []
    for chunk in raw_chunks:
        content  = chunk.get("content", "")
        chunk_id = chunk.get("id") or chunk.get("__id__", "")

        if not _matches_filters(content, filters):
            continue

        source       = _infer_source(content)
        launch_event = _infer_launch_event(content)

        results.append({
            "document":        content,
            "source":          source,
            "date":            _infer_date(content),
            "relevance_score": _relevance_score(chunk),
            "related":         _related_groups(chunk_id, source, launch_event, catalog),
        })

        if len(results) >= 10:
            break

    # -- Best-effort 1-sentence LLM summary, never blocks results on failure
    summary: str | None = None
    if results:
        snippet = "\n\n".join(r["document"][:300] for r in results[:3])
        prompt  = (
            f"You are analysing corpus excerpts from an AI product launch impact study. "
            f"Write exactly 2 sentences summarising the key patterns visible across "
            f"the excerpts below.\n\n"
            f"Search query: {query}\n\nExcerpts:\n{snippet}"
        )
        try:
            from config.llm import get_llm_response
            summary = await asyncio.to_thread(get_llm_response, prompt)
        except Exception as exc:
            msg = str(exc)
            # Daily quota exhausted — frontend renders fallback message
            if any(k in msg for k in ("per-day", "RPD", "per_day", "free-models-per-day")):
                summary = None
            else:
                summary = None  # any LLM error — don't block results

    return {
        "results":       results,
        "summary":       summary,
        "total_matches": len(results),
        "facet_counts":  _facet_counts(catalog),
    }


# ---------------------------------------------------------------------------
# Modal function — serves the FastAPI app
# ---------------------------------------------------------------------------

@app.function(
    image=image,
    secrets=secrets,
    volumes={STORAGE_PATH: vol},
    timeout=120,
    scaledown_window=300,
)
@modal.asgi_app()
def corpus_explorer():
    return web_app
