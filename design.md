# Clivo AI Launch Impact Study — Design Summary

---

## 1. Tasks Completed

**Data Pipeline**
- Built `github_signals.py` — weekly stars/forks collector for 5 GitHub repos via REST API
- Built `trends_signals.py` — monthly Google Trends batch fetcher (3 terms in one batch to preserve co-normalization)
- Built `hn_signals.py` — weekly Hacker News story count collector via Algolia API for 6 AI terms
- Built `data_check.py` — validates all 3 CSVs before any model run (column presence, series coverage, gap detection, no negatives)
- Patched `data/github.csv` — interpolated missing row for `mistralai/client-python` on 2025-06-02 to close a 14-day gap

**LightRAG Ingestion**
- Built `lightrag_ingest.py` — aggregates all 3 signal CSVs into 14 narrative documents with launch-event annotations and inserts them into LightRAG workspace `p2_incrementality`
- Added checkpoint file (`data/ingest_checkpoint.json`) so re-runs skip already-inserted documents

**Causal Models**
- Built `did.py` — Difference-in-Differences on GitHub Stars; Claude Opus 4 launch (2025-05-22); HC3 robust SE; parallel trends test; week-12 durable lift t-test
- Built `causal_impact.py` (v2) — First-Differenced OLS counterfactual on Google Trends; GPT-5 launch (2025-08-07); bootstrap CI; placebo test on Claude AI; month-3 durable lift
- Built `synthetic_control.py` — SLSQP synthetic control on HN post counts; Gemini 3 Pro launch (2025-11-18); permutation inference; week-12 durable lift
- All three scripts produce diagnostic PNG plots and save JSON results to `data/`

**FastAPI Backend (Phase 3)**
- Built `api/main.py` — 6 spec routes under `/api` prefix plus 2 extras
- Implemented `GET /api/signals/{product}/{signal}` with frequency-aware event labels (weekly vs monthly)
- Implemented `GET /api/summary` — ranked lift table aggregated across all 3 model results

**Modal Corpus Explorer (Phase 4)**
- Built `modal_corpus.py` — Modal ASGI app with `POST /search` (filtered vector search + LLM graph summary) and `POST /entities` (pure graph traversal, no LLM)
- Persistent `modal.Volume` for NetworkX graph storage across cold starts
- Rate-limit guard: only `graph_summary` uses LLM; search results never blocked on LLM failure

---

## 2. Files Changed

| File | Action |
|------|--------|
| `github_signals.py` | Created |
| `trends_signals.py` | Created |
| `hn_signals.py` | Created |
| `data_check.py` | Created |
| `data/github.csv` | Patched (interpolated gap row) |
| `lightrag_ingest.py` | Created; later patched (`asyncio.sleep`, smarter exception handling) |
| `did.py` | Created; patched (removed `post_end` hard cutoff) |
| `causal_impact.py` | Created (v1 level OLS); fully rewritten (v2 first-diff OLS) |
| `synthetic_control.py` | Created; patched (Claude removed from donor pool) |
| `api/__init__.py` | Created |
| `api/main.py` | Created; rewritten to add `/api` prefix, hyphen slugs, signals and summary endpoints |
| `modal_corpus.py` | Created |
| `lightrag-corpus/corpus.py` | Modified — added `llm_model_max_async=1` |
| `lightrag-corpus/config/llm.py` | Modified — added `_with_retry()` with header-aware backoff + jitter; `import random`; embedding call wrapped |

---

## 3. Errors Tackled

| Error | Root Cause | Fix |
|-------|-----------|-----|
| `[Errno 11004] getaddrinfo failed` | Supabase free-tier direct host DNS not resolving | Switched to pooler host `aws-1-ap-south-1.pooler.supabase.com` |
| `ModuleNotFoundError: No module named 'openai'` | openai not installed in Clivo venv | `pip install openai` in project venv |
| OpenRouter 429 rate limit loop | 4 parallel LightRAG workers exceeding 16–20 RPM | `_with_retry()` with X-RateLimit-Reset header + jitter; `llm_model_max_async=1` |
| `data_check.py` gap failure | `mistralai/client-python` missing 2025-06-02 (14-day gap) | Interpolated row (stars=5, forks=1) inserted into github.csv |
| `UnicodeEncodeError` on Windows cp1252 | Print statements using Unicode chars (`→`, `─`, `≥`, `×`, `α`) | Replaced all non-ASCII chars with ASCII equivalents throughout analysis scripts |
| CausalImpact counterfactuals out of bounds (77–374 on 0–100 scale) | Google Trends co-normalization: ChatGPT surge made it the 100-anchor, collapsing covariates | Rewrote to first-differenced OLS; counterfactual = `last_pre + cumsum(predicted_deltas)` |
| Synthetic control Claude contamination | Claude HN posts surged 78→565/week post-Nov 2025 from its own independent launch event | Removed Claude from `DONORS`; pool reduced to 4 (GPT-5, Llama, Mistral, DeepSeek) |
| DiD truncated post-period | Hard `post_end` cutoff at 12 weeks discarded all data beyond Aug 2025 | Removed the cutoff; full post-period used for regression; `POST_WEEKS=12` retained only for week-12 durable lift point |
| API wrong URL structure | Routes built as `/results/causal_impact` (underscores, no prefix) vs spec `/api/results/causal-impact` | Rewrote with `APIRouter(prefix="/api")`; hyphenated slugs throughout |
| `signals` monthly event labeling missed | `_event_label()` used day-diff window (`0 <= diff < 7`); trends rows land on the 1st so Aug 1 row had diff = -6 for Aug 7 launch | Added `freq` parameter; monthly signals matched by year-month equality |
| `'Image' object has no attribute 'copy_local_dir'` | Method removed in Modal 1.x | Replaced with `Image.add_local_dir()` |
| `module 'modal' has no attribute 'Mount'` | `modal.Mount` deprecated in Modal 1.x | Switched to `Image.add_local_dir(copy=True)` |
| `DeprecationError: container_idle_timeout renamed to scaledown_window` | Modal 1.4.2 API change | Renamed parameter |
| Modal heartbeat `APP_STATE_STOPPED` loop error | Race condition when `modal serve` session terminated | Non-issue; cosmetic cleanup log from serve teardown |

---

## 4. Key Architectural Decisions

**Google Trends co-normalization → First-Differenced OLS**
- Level OLS on Trends data is unidentified: when one term surges to 100, all others are rescaled relative to it within the same batch, breaking the covariate relationship
- First-differencing operates on within-window deltas, which are immune to cross-term rescaling
- Counterfactual reconstructed as `last_pre_level + cumsum(predicted_deltas)`

**LightRAG rate-limit hardening (3-layer)**
- Layer 1: `_with_retry()` in `config/llm.py` — reads `X-RateLimit-Reset` epoch-ms header for precise sleep; exponential fallback with jitter when header absent
- Layer 2: `llm_model_max_async=1` in `corpus.py` LightRAG constructor — serializes all LLM calls, preventing parallel workers from stacking 429s
- Layer 3: `await asyncio.sleep()` in `lightrag_ingest.py` — non-blocking inter-document delay keeps effective RPM ≤ 15

**Supabase pooler over direct host**
- Free-tier Supabase projects pause after inactivity; direct host DNS (`db.*.supabase.co`) fails while paused
- Pooler host (`aws-1-ap-south-1.pooler.supabase.com`) resolves and connects independently of project pause state

**FastAPI `/api` router structure**
- All spec routes mounted via `APIRouter(prefix="/api")` for clean separation
- `/api/signals/{product}/{signal}` uses a product registry mapping URL slugs to CSV terms + data source + launch date; frequency-aware event labeling handles monthly (trends) vs weekly (github, hn) data
- `/api/summary` aggregates all 3 JSON result files at request time — no pre-computation, always reflects latest model run

**Modal corpus explorer design**
- `Image.add_local_dir()` bakes `lightrag-corpus/` code into the image at deploy time (excluding venv, storage, .env)
- Modal secrets inject Supabase and OpenRouter credentials; no credentials in code or image
- `modal.Volume` persists the NetworkX graph file across container cold starts
- `graph_summary` is the only LLM-dependent field in `/search`; daily quota exhaustion sets it to `null` and never blocks the `results` array
- `/entities` is pure graph traversal (`get_node`, `get_node_edges`, `has_node`) — zero LLM calls, always fast
