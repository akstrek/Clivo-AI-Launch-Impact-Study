"""
lightrag_ingest.py
------------------
Aggregate the three signal CSVs into 14 rich narrative documents and insert
them into the shared LightRAG corpus under workspace="p2_incrementality".

Rate-limit design (OpenRouter free tier: 50 RPD / 20 RPM):
  - LightRAG makes 1 LLM + 1 embedding call per chunk.
  - 14 docs × ~3 chunks = ~42 chunks × 2 calls = ~84 total API calls.
  - Documents are inserted one at a time with a 4-second inter-document sleep
    (≈ 15 effective RPM, safely under the 20 RPM cap).
  - A checkpoint file (data/ingest_checkpoint.json) records every successfully
    inserted doc_id so a re-run skips already-processed documents if the daily
    quota is hit mid-run.

Documents produced (14 total):
  GitHub  (5): one per repo — weekly stars/forks, full period
  Trends  (3): one per term — weekly interest index, full period
  HN      (6): one per term — weekly post counts, full period

Each document uses explicit launch-event annotations so LightRAG can extract
the causal structure (launch event → metric change) during graph build.
"""

import asyncio
import json
import os
import sys

# Windows consoles default to a codepage (e.g. cp1252) that can't encode the
# en-dash/le-sign characters in this script's status messages, crashing on
# the first print. Force UTF-8 stdout regardless of the host console.
sys.stdout.reconfigure(encoding="utf-8")

import pandas as pd

import config

# ---------------------------------------------------------------------------
# Shared corpus path
# ---------------------------------------------------------------------------

CORPUS_DIR = str(config.CORPUS_DIR)
if CORPUS_DIR not in sys.path:
    sys.path.insert(0, CORPUS_DIR)

# This repo's own config.py already sits in sys.modules under the name
# "config" (from the `import config` above) -- left in place, it shadows
# the sibling lightrag-corpus repo's config/ PACKAGE (config/llm.py) that
# corpus.py lazily imports from insert_documents() -> _build_llm_func(),
# causing "No module named 'config.llm'; 'config' is not a package" on the
# first insert call. Drop the cached entry so that lazy import re-resolves
# against CORPUS_DIR (now at sys.path[0]) instead. Safe: every use of this
# repo's config below (LAUNCH_EVENTS, etc.) already holds a direct reference
# via the `config` name bound above, independent of the sys.modules cache.
del sys.modules["config"]

from corpus import insert_documents  # noqa: E402

WORKSPACE        = "p2_incrementality"
INTER_DOC_SLEEP  = 4.0   # seconds between insert calls — keeps effective RPM ≤ 15
CHECKPOINT_PATH  = os.path.join("data", "ingest_checkpoint.json")

# ---------------------------------------------------------------------------
# Launch event metadata
# ---------------------------------------------------------------------------

# repo / Trends term / HN term → (launch date, event label), derived from
# config.LAUNCHES + config.PRODUCTS so a new launch registered in config.py
# doesn't also need a manual edit here. Three GitHub reference repos used
# only for cross-launch signal comparison (openai-python,
# generative-ai-python, llama) have no product slug in config.PRODUCTS, so
# they're listed explicitly.
LAUNCH_EVENTS: dict[str, tuple] = {
    "openai/openai-python":               (config.launch_date("gpt-5"),        "GPT-5 launch"),
    "google-gemini/generative-ai-python": (config.launch_date("gemini-3-pro"), "Gemini 3 Pro launch"),
    "meta-llama/llama":                   (None, None),
}
for _slug, (_source, _term, _launch_slug) in config.PRODUCTS.items():
    _date  = config.launch_date(_launch_slug)
    _label = f"{config.LAUNCHES[_launch_slug]['name']} launch" if _launch_slug else None
    LAUNCH_EVENTS[_term] = (_date, _label)
del _slug, _source, _term, _launch_slug, _date, _label


def _week_label(week_str: str, launch_date: str | None) -> str:
    """Annotate a week with its relationship to the launch date."""
    if launch_date is None:
        return week_str
    from datetime import datetime, timedelta
    w   = datetime.strptime(week_str,  "%Y-%m-%d")
    ldt = datetime.strptime(launch_date, "%Y-%m-%d")
    diff_weeks = (w - ldt).days // 7
    if diff_weeks == 0:
        return f"{week_str} [LAUNCH WEEK]"
    elif -4 <= diff_weeks < 0:
        return f"{week_str} [pre-launch {abs(diff_weeks)}w]"
    elif 1 <= diff_weeks <= 12:
        return f"{week_str} [post-launch +{diff_weeks}w]"
    return week_str


# ---------------------------------------------------------------------------
# Document builders
# ---------------------------------------------------------------------------

def build_github_doc(repo: str, df: pd.DataFrame) -> tuple[str, str]:
    """Return (doc_id, text) for one GitHub repo."""
    launch_date, event_label = LAUNCH_EVENTS.get(repo, (None, None))
    header_lines = [
        f"=== SIGNAL REPORT: GitHub Activity — {repo} ===",
        f"Analysis period : {df['week'].min()} to {df['week'].max()}",
        f"Signal type     : weekly new forks",
    ]
    if launch_date:
        header_lines.append(f"Key launch event: {event_label} on {launch_date}")
    header_lines += [
        "",
        f"The repository {repo} is the official SDK/client library tracked as part of "
        f"the AI Launch Impact Study. Fork additions indicate active integration "
        f"activity. (Star tracking was dropped: GitHub restricted the stargazers "
        f"listing endpoint to repo admins/collaborators as of 2026-06-30.)",
        "",
        "Weekly data (week Monday | new_forks):",
    ]

    rows_text = []
    for _, row in df.iterrows():
        label = _week_label(row["week"], launch_date)
        rows_text.append(
            f"  {label} | forks_added={row['forks_added']}"
        )

    return f"github_{repo.replace('/', '_')}", "\n".join(header_lines + rows_text)


def build_trends_doc(term: str, df: pd.DataFrame) -> tuple[str, str]:
    """Return (doc_id, text) for one Trends term."""
    launch_date, event_label = LAUNCH_EVENTS.get(term, (None, None))
    header_lines = [
        f"=== SIGNAL REPORT: Google Trends — '{term}' ===",
        f"Analysis period : {df['week'].min()} to {df['week'].max()}",
        f"Signal type     : weekly search interest index (0–100, Google-normalised)",
    ]
    if launch_date:
        header_lines.append(f"Key launch event: {event_label} on {launch_date}")
    header_lines += [
        "",
        f"This report covers weekly Google Trends search interest for the term '{term}'. "
        f"The index is relative (100 = peak interest in the period); all three AI terms "
        f"(ChatGPT, Claude AI, Gemini AI) were fetched in a single batch to ensure "
        f"the scale is comparable across terms.",
        "",
        "Weekly data (week Monday | interest_index):",
    ]

    rows_text = []
    for _, row in df.iterrows():
        label = _week_label(row["week"], launch_date)
        rows_text.append(f"  {label} | interest={row['interest']}")

    return f"trends_{term.lower().replace(' ', '_')}", "\n".join(header_lines + rows_text)


def build_hn_doc(term: str, df: pd.DataFrame) -> tuple[str, str]:
    """Return (doc_id, text) for one HN term."""
    launch_date, event_label = LAUNCH_EVENTS.get(term, (None, None))
    header_lines = [
        f"=== SIGNAL REPORT: Hacker News Posts — '{term}' ===",
        f"Analysis period : {df['week'].min()} to {df['week'].max()}",
        f"Signal type     : weekly story count (Algolia HN API, tag=story)",
    ]
    if launch_date:
        header_lines.append(f"Key launch event: {event_label} on {launch_date}")
    header_lines += [
        "",
        f"This report counts Hacker News top-level stories mentioning '{term}' each week. "
        f"Story counts reflect developer and tech community discussion volume, distinct "
        f"from comment volume. The term '{term}' is used as the Algolia search query.",
        "",
        "Weekly data (week Monday | hn_story_count):",
    ]

    rows_text = []
    for _, row in df.iterrows():
        label = _week_label(row["week"], launch_date)
        rows_text.append(f"  {label} | post_count={row['post_count']}")

    return f"hn_{term.lower().replace('-', '_').replace(' ', '_')}", \
           "\n".join(header_lines + rows_text)


# ---------------------------------------------------------------------------
# Build all 14 documents
# ---------------------------------------------------------------------------

def build_all_documents() -> list[tuple[str, str]]:
    docs: list[tuple[str, str]] = []

    # GitHub (5 docs)
    df_gh = pd.read_csv(os.path.join("data", "github.csv"))
    for repo, grp in df_gh.groupby("repo"):
        doc_id, text = build_github_doc(repo, grp.sort_values("week"))
        docs.append((doc_id, text))
    print(f"GitHub docs : {sum(1 for d in docs if d[0].startswith('github'))}")

    # Trends (3 docs)
    df_tr = pd.read_csv(os.path.join("data", "trends.csv"))
    df_tr_2025 = df_tr[df_tr["week"] >= "2025-01-01"]
    for term, grp in df_tr_2025.groupby("term"):
        doc_id, text = build_trends_doc(term, grp.sort_values("week"))
        docs.append((doc_id, text))
    print(f"Trends docs : {sum(1 for d in docs if d[0].startswith('trends'))}")

    # HN (6 docs)
    df_hn = pd.read_csv(os.path.join("data", "hn.csv"))
    for term, grp in df_hn.groupby("term"):
        doc_id, text = build_hn_doc(term, grp.sort_values("week"))
        docs.append((doc_id, text))
    print(f"HN docs     : {sum(1 for d in docs if d[0].startswith('hn'))}")

    print(f"Total docs  : {len(docs)}\n")
    return docs


# ---------------------------------------------------------------------------
# Checkpoint helpers
# ---------------------------------------------------------------------------

def load_checkpoint() -> set[str]:
    if os.path.exists(CHECKPOINT_PATH):
        with open(CHECKPOINT_PATH) as f:
            return set(json.load(f).get("completed", []))
    return set()


def save_checkpoint(completed: set[str]) -> None:
    with open(CHECKPOINT_PATH, "w") as f:
        json.dump({"completed": sorted(completed)}, f, indent=2)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

async def ingest() -> None:
    docs       = build_all_documents()
    completed  = load_checkpoint()
    pending    = [(did, txt) for did, txt in docs if did not in completed]

    if not pending:
        print("All documents already inserted (checkpoint is complete).")
        print("Delete data/ingest_checkpoint.json to re-run from scratch.")
        return

    print(f"Documents to insert : {len(pending)}  (skipping {len(completed)} already done)")
    print(f"Estimated API calls : ~{len(pending) * 6}  (3 chunks × 2 calls each)")
    print(f"Inter-doc sleep     : {INTER_DOC_SLEEP}s  (≤15 RPM effective)\n")

    for i, (doc_id, text) in enumerate(pending, start=1):
        print(f"  [{i:>2}/{len(pending)}] Inserting '{doc_id}' ({len(text):,} chars) … ", end="", flush=True)
        try:
            await insert_documents([text], workspace=WORKSPACE)
            completed.add(doc_id)
            save_checkpoint(completed)
            print("done")
        except Exception as exc:
            msg = str(exc)
            print(f"FAILED — {exc}")
            if any(k in msg for k in ("per-day", "per_day", "RPD", "free-models-per-day")):
                print("  Daily quota exhausted. Re-run tomorrow.")
                break
            print("  Skipping to next document (checkpoint saved; will retry on next run).")

        if i < len(pending):
            await asyncio.sleep(INTER_DOC_SLEEP)

    inserted_this_run = len(pending) - sum(1 for did, _ in pending if did not in completed)
    print(f"\n{'='*55}")
    print(f"Workspace      : {WORKSPACE}")
    print(f"Inserted today : {inserted_this_run}")
    print(f"Total done     : {len(completed)}/{len(docs)}")
    if len(completed) < len(docs):
        remaining = len(docs) - len(completed)
        print(f"Remaining      : {remaining}  — re-run tomorrow if quota hit")
    else:
        print("Status         : COMPLETE — all 14 documents inserted")


print(f"LightRAG ingest — workspace='{WORKSPACE}'")
print(f"Corpus dir : {CORPUS_DIR}")
print(f"LLM        : nvidia/nemotron-3-super-120b-a12b:free (OpenRouter)")
print(f"Embedding  : nvidia/llama-nemotron-embed-vl-1b-v2:free (OpenRouter)")
print(f"Rate limit : 50 RPD / 20 RPM\n")
asyncio.run(ingest())
