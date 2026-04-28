"""
modal_corpus.py
---------------
Modal app — Research Corpus Explorer for the AI Launch Impact Study.

Two web endpoints:
  POST /search   -- filtered semantic search + LightRAG graph summary
  POST /entities -- pure graph traversal, no LLM

Deploy:
  modal deploy modal_corpus.py

Serve locally (hot-reload):
  modal serve modal_corpus.py

Required Modal secrets (create once):
  modal secret create clivo-supabase \\
    SUPABASE_URL=... SUPABASE_PORT=5432 \\
    SUPABASE_USER=... SUPABASE_PASSWORD=... SUPABASE_DB=postgres

  modal secret create clivo-openrouter \\
    OPENROUTER_API_KEY=...

  modal secret create clivo-llm-config \\
    LLM_PROVIDER=openrouter \\
    LLM_MODEL=nvidia/nemotron-3-super-120b-a12b:free \\
    EMBEDDING_MODEL=nvidia/llama-nemotron-embed-vl-1b-v2:free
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
    description="Filtered semantic search and graph traversal over the AI Launch Impact corpus.",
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
# ---------------------------------------------------------------------------

FILTER_KEYWORDS: dict[str, dict[str, list[str]]] = {
    "launch_event": {
        "gpt-5":        ["GPT-5", "gpt5", "OpenAI", "ChatGPT", "GPT5"],
        "claude-opus-4":["Claude Opus 4", "Claude", "Anthropic", "anthropic-sdk"],
        "gemini-3-pro": ["Gemini 3 Pro", "Gemini", "Google", "google-gemini"],
    },
    "signal_source": {
        "github": ["github", "GitHub", "stars", "forks", "repository", "stars_added"],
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

def _infer_source(text: str) -> str:
    t = text.lower()
    if any(k in t for k in ("github", "stars_added", "forks_added", "repository")):
        return "github"
    if any(k in t for k in ("google trends", "interest index", "interest=")):
        return "trends"
    if any(k in t for k in ("hacker news", "post_count", "hn_story")):
        return "hn"
    return "web"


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


class EntityRequest(BaseModel):
    entity_id: str


# ---------------------------------------------------------------------------
# POST /search
# ---------------------------------------------------------------------------

@web_app.post("/search")
async def search(body: SearchRequest) -> dict:
    """
    Filtered semantic search over the LightRAG corpus.

    Returns up to 10 matching chunks (post-filter), graph neighbors for each,
    and a 2-sentence LLM graph summary (null if daily quota exhausted).
    Never blocks results on LLM failure.
    """
    query = body.query.strip()
    if not query:
        return {"results": [], "graph_summary": None, "total_matches": 0}

    rag     = await _get_rag()
    filters = body.filters.model_dump()

    # -- Vector search: top-20 candidates
    raw_chunks = await rag.chunks_vdb.query(query, top_k=20)

    # -- Post-filter + build result list
    results = []
    for chunk in raw_chunks:
        content  = chunk.get("content", "")
        chunk_id = chunk.get("id") or chunk.get("__id__", "")

        if not _matches_filters(content, filters):
            continue

        # -- Graph neighbors via entities_vdb + graph edges
        neighbors: list[dict] = []
        try:
            # Find entities associated with this chunk's content
            entity_hits = await rag.entities_vdb.query(content[:500], top_k=3)
            for ent in entity_hits:
                ent_id = ent.get("entity_name") or ent.get("id", "")
                if not ent_id:
                    continue
                edges = await rag.chunk_entity_relation_graph.get_node_edges(ent_id)
                if edges:
                    for src, tgt in edges[:3]:
                        neighbor = tgt if src == ent_id else src
                        node_data = await rag.chunk_entity_relation_graph.get_node(neighbor) or {}
                        neighbors.append({
                            "entity":       neighbor,
                            "relationship": node_data.get("description", node_data.get("keywords", "")),
                        })
        except Exception:
            pass

        results.append({
            "document":        content,
            "source":          _infer_source(content),
            "date":            _infer_date(content),
            "relevance_score": _relevance_score(chunk),
            "graph_neighbors": neighbors[:5],
        })

        if len(results) >= 10:
            break

    # -- Graph summary: 1 LLM call, never blocks results on failure
    graph_summary: str | None = None
    if results:
        snippet = "\n\n".join(r["document"][:300] for r in results[:3])
        prompt  = (
            f"You are analysing corpus excerpts from an AI product launch impact study. "
            f"Write exactly 2 sentences summarising the key entity relationships and "
            f"causal patterns visible across the excerpts below.\n\n"
            f"Search query: {query}\n\nExcerpts:\n{snippet}"
        )
        try:
            from config.llm import get_llm_response
            graph_summary = await asyncio.to_thread(get_llm_response, prompt)
        except Exception as exc:
            msg = str(exc)
            # Daily quota exhausted — frontend renders fallback message
            if any(k in msg for k in ("per-day", "RPD", "per_day", "free-models-per-day")):
                graph_summary = None
            else:
                graph_summary = None  # any LLM error — don't block results

    return {
        "results":       results,
        "graph_summary": graph_summary,
        "total_matches": len(results),
    }


# ---------------------------------------------------------------------------
# POST /entities
# ---------------------------------------------------------------------------

@web_app.post("/entities")
async def entities(body: EntityRequest) -> dict:
    """
    Pure graph traversal for a given entity — no LLM call.

    Returns the entity's node properties and all connected entities
    with their relationship types, sorted by edge weight descending.
    """
    entity_id = body.entity_id.strip()
    if not entity_id:
        return {"entity_id": entity_id, "found": False, "connected_entities": [], "degree": 0}

    rag   = await _get_rag()
    graph = rag.chunk_entity_relation_graph

    exists = await graph.has_node(entity_id)

    # Case-insensitive fallback if exact match fails
    if not exists:
        all_nodes = await graph.get_all_nodes()
        node_map  = {(n.get("entity_name") or n.get("id", "")).lower(): (n.get("entity_name") or n.get("id", "")) for n in all_nodes}
        canonical = node_map.get(entity_id.lower())
        if canonical:
            entity_id = canonical
            exists    = True

    if not exists:
        return {"entity_id": entity_id, "found": False, "connected_entities": [], "degree": 0}

    node_props = await graph.get_node(entity_id) or {}
    edges      = await graph.get_node_edges(entity_id) or []

    connected: list[dict] = []
    for src, tgt in edges:
        neighbor   = tgt if src == entity_id else src
        nbr_data   = await graph.get_node(neighbor) or {}
        connected.append({
            "entity":        neighbor,
            "relationship":  nbr_data.get("description", nbr_data.get("keywords", "")),
            "entity_type":   nbr_data.get("entity_type", ""),
            "weight":        round(float(nbr_data.get("weight", 1.0)), 4),
        })

    connected.sort(key=lambda x: -x["weight"])

    return {
        "entity_id":          entity_id,
        "found":              True,
        "entity_type":        node_props.get("entity_type", ""),
        "description":        node_props.get("description", ""),
        "connected_entities": connected,
        "degree":             len(connected),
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
