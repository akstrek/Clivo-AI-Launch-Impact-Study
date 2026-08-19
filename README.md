<div align="center">

# AI Startup Incrementality Analyzer

**Does an AI product launch actually move the needle, or just generate noise?**

[![ci](https://github.com/akstrek/Clivo-AI-Launch-Impact-Study/actions/workflows/ci.yml/badge.svg)](https://github.com/akstrek/Clivo-AI-Launch-Impact-Study/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=flat&logo=python&logoColor=white)](https://python.org)
[![React](https://img.shields.io/badge/React-19-61DAFB?style=flat&logo=react&logoColor=black)](https://react.dev)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=flat&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![LightRAG](https://img.shields.io/badge/LightRAG-1.4-E5FF00?style=flat&logoColor=black)](https://github.com/HKUDS/LightRAG)
[![Supabase](https://img.shields.io/badge/Supabase-pgvector-3ECF8E?style=flat&logo=supabase&logoColor=white)](https://supabase.com)
[![Modal](https://img.shields.io/badge/Modal-serverless-7C3AED?style=flat)](https://modal.com)
[![Vercel](https://img.shields.io/badge/Vercel-deployed-000000?style=flat&logo=vercel&logoColor=white)](https://vercel.com)

</div>

---

## 🔍 What This Is

This project applies three peer-reviewed causal inference methods to quantify the real-world impact of major AI product launches: Claude Opus 4, GPT-5, and Gemini 3 Pro, measured across GitHub, Google Trends, and Hacker News signals. Unlike correlation-based dashboards, each method explicitly constructs a counterfactual, modeling what would have happened without the launch. Each method page has a launch-event dropdown, so you can swap between all three launches and watch the headline, verdict banner, charts, and stats recompute for that specific combination, rather than just relabeling one fixed result. A LightRAG semantic search over the full signal corpus lets you interrogate the narrative behind the numbers, and a gated admin console called Launchpad turns onboarding a brand-new launch event into a self-service, mostly-automated pipeline instead of a manual code change (see below).

**At a glance:**
- 🔬 Three independent causal methods that cross-check each other's conclusions, not one number dressed up three ways
- 📈 Real signals: GitHub developer activity, Google Trends search interest, and Hacker News community chatter
- 🧭 Honest verdicts: every result is labeled confirmed, exploratory, or not significant, never quietly rounded up
- ⚡ Fully static hosting for the public site: no live backend to keep warm, nothing that can time out on a cold start

---

## 🚀 Live Demo

**→ [clivo-ai-launch-impact-study.vercel.app](https://clivo-rouge.vercel.app/)**

> Pre-rendered static results on Vercel · Corpus explorer on Modal · Embeddings on Supabase pgvector

---

## 📐 Methods

Each method answers the same question ("what was the causal effect of the launch?") but makes different assumptions and suits different data structures.

| Method | Page | Key Assumption | Signal Used | Formula | Alternatives Considered |
|--------|------|---------------|-------------|---------|------------------------|
| **Difference-in-Differences** | `/did` | Parallel trends: treatment and control would have moved together without the launch | GitHub weekly forks added: the launch's own SDK repo vs. `mistralai/client-python` (control, fixed across all 3 launch options; GitHub restricted the stargazers-listing endpoint to admins/collaborators as of 2026-06-30, so forks replaced stars as the outcome metric) | `ATT = (Ȳ₁ₚₒₛₜ − Ȳ₁ₚᵣₑ) − (Ȳ₀ₚₒₛₜ − Ȳ₀ₚᵣₑ)` | Interrupted time series rejected: no clean control group without DiD |
| **Causal Impact (First-Diff OLS)** | `/causal-impact` | The other two Trends terms predict the treated term's trajectory in the absence of its launch | Google Trends interest index (0–100): treated term is the launch's own product name, covariates are the other 2 of the 3 tracked terms | `Δyₜ = α + βΔXₜ + εₜ`, with the counterfactual reconstructed as `y_T0 + Σ(β̂ΔXₜ)`; falls back to a naive no-covariate baseline (`primary_model`) whenever the covariates aren't jointly F-significant | Level OLS rejected: Google Trends co-normalization makes covariate relationships unidentified when one term dominates at 100. A naive iid bootstrap over the (serially correlated) monthly effects was also rejected, replaced with a Monte Carlo simulation that draws from `model.cov_params()` to propagate parameter (not just residual) uncertainty through the cumsum, so the CI widens with the post-period horizon instead of understating it. A 2-direction placebo battery (each non-treated term regressed on the remaining term) must also pass for `significant` to be `true` |
| **Synthetic Control** | `/synthetic-control` | A weighted mix of donor products mimics the treated unit's pre-launch *trajectory* (fit demeaned, then reconstructed to levels via an intercept; see limitation below) | HN weekly post count for the launch's own product term vs a per-launch donor pool, hand-curated from a contamination audit that flags any donor whose own post-period deviates sharply from its own pre-period (own-launch spillover) | `min_W \|\|X̃_treated − X̃_donors · W\|\|²` subject to `W ≥ 0, ΣW = 1`, level series `= X_donors·W + (X̄_treated − X̄_donors·W)` | DiD rejected for HN: no single clean control. Bayesian SCM rejected due to small donor pool. Raw-level SCM rejected: the treated term's pre-period level exceeds every donor's, so a convex combination of levels can never reach it |

### Why these three methods?

Each covers a failure mode of the others. DiD needs a control group. CausalImpact needs covariates. Synthetic Control needs neither, just pre-launch fit. Running all three on different signals is a robustness check: if all three point to a durable lift, it's credible.

---

## 📊 Key Results

Each method page defaults to the launch it's historically been validated against; a dropdown lets you switch to either of the other two. The table below shows each method's **default** launch, the one combination each method's own honesty and robustness checks have been most thoroughly stress-tested against.

| Launch | Method | Signal | Effect Estimate | Month/Week-12 Gap | Durable? | Significant? |
|--------|--------|--------|----------------|------------|---------|-------------|
| Claude Opus 4 (May 2025) | Diff-in-Differences | GitHub Forks | +4.82 forks/wk (SE 1.04) | N/A | ✅ Yes | ✅ p < 0.001 |
| GPT-5 (Aug 2025) | Causal Impact OLS | Google Trends | −14.27 index pts (naive baseline)† | −13.3 pts (Dec) | ❌ No | ❌ Not significant (CI `[-36.2, 7.34]` includes 0) |
| Gemini 3 Pro (Nov 2025) | Synthetic Control | HN Posts | +18.83 posts/wk (demeaned)‡ | +34.83 posts (wk 12) | ❌ No (fit gate failed) | 🟡 Top-ranked (p floor 0.20), "suggestive" but not durable |

<details>
<summary><strong>† Caveat on Causal Impact:</strong> why "no effect detected" is the honest read, not a null result</summary>
<br>

The pre-period first-difference regression has R² = 0.0416 (`model_quality.r2_pass = false`), and the joint F-test on the two covariates (Claude AI, Gemini AI Trends) is not significant (p = 0.564, `covariates_significant = false`). In plain terms, those covariates don't reliably predict ChatGPT's month-to-month changes. Per the method's own honesty gate, this demotes the covariate-adjusted estimate (mean effect −32.54, CI `[-74.3, 8.29]`) to a secondary reference and promotes the **naive no-covariate baseline** (−14.27, CI `[-36.2, 7.34]`, not significant) to `primary_model`. The 2-direction placebo battery does pass (`placebo_pass = true`), but combined with the weak R² and non-significant covariates, the honest read is **no statistically robust effect detected**, not the "significant drop" a covariate-adjusted point estimate alone would suggest. Claude AI and Gemini AI Trends are also not independent controls: `trends.csv` has only these 3 terms, fetched in the same Google Trends batch as the treated ChatGPT series (see `model_quality.donor_pool_caveat` in the results JSON).

</details>

<details>
<summary><strong>‡ Caveat on Synthetic Control:</strong> why this is "suggestive," not "durable"</summary>
<br>

Two donor-weighting variants are fit and reported side by side (`variants.level` and `variants.demeaned`). The demeaned variant is primary here because it fits far better (relative MSPE 0.4416 vs. 4.3729 for the level fit) and gives non-degenerate, equal weights (GPT-5, Llama, Mistral, and DeepSeek each 0.25) instead of collapsing onto a single donor. The level variant, denied that demeaning, collapses entirely onto **DeepSeek** (weight 1.0), since DeepSeek is the only donor whose pre-period level comes close to Gemini's. Neither variant clears the pre-registered <5% relative-MSPE gate, so `mspe_pass = false` and the verdict is capped at **"suggestive"**: the gap is real and top-ranked among all 5 units, but the pre-period fit isn't trustworthy enough to call it "durable." With only 4 donors, the permutation test's minimum achievable p-value is 0.20 by construction, so "top-ranked" is the strongest claim the data support, not `p < 0.05`. A contamination audit (own-launch post-vs-pre level shift, z > 2) flags GPT-5 and Claude as compromised donors wherever *their own* launch is in the pre/post window. This donor pool keeps GPT-5 for Gemini's window as a deliberately verified exception, since its own launch predates Gemini's pre-period start, while the GPT-5 and Claude Opus 4 launch pages use a donor pool that swaps in Gemini instead.

</details>

Switching the dropdown to a non-default launch on any page surfaces that combination's own real result. Several of the 6 non-default combinations land in `warning`, `critical`, or `exploratory` verdict states rather than a confident finding, since only the 3 defaults above have been this deeply stress-tested. That's the honest behavior, not a bug: DiD's GPT-5 and Gemini 3 Pro options, for example, report a parallel-trends warning from the treated repo's own pre-period slope.

---

## 🖥️ Pages

### Dashboard
Aggregates lift estimates across all three models into a ranked summary table. HeroMetricCards show the largest lift, method, and 95% CI at a glance. The Signal Explorer lets you plot any product-signal combination with the launch event marked.

![Dashboard](./screenshots/dashboard.png)

### DiD Page
Shows the treatment vs. control GitHub weekly-forks-added trajectory relative to launch week, along with the per-week treatment effect and its 95% CI band. A robustness banner reports whether the parallel trends assumption holds, based on the p-value from a placebo pre-trend regression. At the top of the page, next to the confidence badge, a launch dropdown switches the treated repo and launch date among Claude Opus 4, GPT-5, and Gemini 3 Pro. The control repo (`mistralai/client-python`) stays fixed across all three, since the parallel-trends check self-diagnoses a bad pairing rather than needing a per-launch control.

![DiD](./screenshots/did.png)

### Causal Impact Page
Three stacked charts show the observed vs. counterfactual interest index, the pointwise monthly effect, and the cumulative effect. The sidebar table gives month-1, latest-month, and mean effects with CI, plus a model-quality panel: pre-period R², a covariate-independence caveat, and a two-direction placebo battery (each non-treated Trends term regressed on the remaining one). All of these must pass, alongside the covariate joint-F-significance gate, for the covariate-adjusted estimate to be trusted over the naive baseline. A launch dropdown switches which of the 3 Trends terms is treated, and the other two automatically become covariates. Very recent launches with fewer than 3 post-launch months are flagged `insufficient_post_period_data` and shown as an honest "not enough data yet" state rather than a forced fit.

![Causal Impact](./screenshots/causal_impact.png)

### Synthetic Control Page
Plots the treated term's actual HN post count against its demeaned-fit synthetic counterpart, equal-weighted across the launch's donor pool and reconstructed to levels via an intercept. A raw-level SCM fit is also computed, but it typically collapses to a degenerate single-donor weight, because the treated unit's pre-period post level exceeds every donor's: the treated unit sits outside the convex hull of levels, so no convex combination of donors can reach it. Demeaning matches trajectories instead and is used as the primary variant. Effect milestone tiles show week-1, week-4, and week-12 gaps. A validity panel reports the relative-MSPE fit-quality gate, the permutation p-value against its 0.20 floor (5 units total), and the resulting verdict: "durable" only when the fit gate, top rank, and week-12 sign all pass, "suggestive" otherwise. A launch dropdown in the validity panel's header row switches the treated HN term, and each launch's donor pool is hand-curated from a contamination audit that flags any donor whose own HN activity spiked around its own launch date.

![Synthetic Control](./screenshots/synthetic_control.png)

### Corpus Explorer
Semantic search over the full signal corpus (GitHub, Google Trends, HN, and web) powered by LightRAG on Supabase pgvector. Filter by launch event, signal source, time window, or sentiment. Each result surfaces related documents elsewhere in the corpus that share its launch event or signal source, a deterministic tag match against known metadata, computed inline with the search itself. Every query also fires a live web search (Tavily API, via a server-side Vercel function) in parallel with the slower LightRAG corpus search, not chained after it, so fast results land on screen while the corpus service cold-starts (up to ~90s). These appear in a clearly separate "LIVE WEB RESULTS" panel with an explicit disclaimer: uncurated, and **not** part of the tracked 14-document corpus or the causal analysis.

![Corpus Explorer](./screenshots/corpus.png)

### Launchpad
A gated admin console (`/launchpad`, shared-secret `X-Launchpad-Key` header) that turns onboarding a new AI-launch event into a submit-and-forget pipeline. It probes each source for existence, collects GitHub, Trends, and HN data, runs the same contamination audit and donor/covariate/control selection the causal scripts use, precomputes all three methods into a staging directory, then publishes as one atomic GitHub commit. Auto-publish is on by default, and an override is always available, before or after publish, that shows the *entire* candidate pool per method with its real audit numbers, not just the auto-picked subset, so overriding is an informed judgment call rather than a guess. A public, ungated hero section above the key-entry form explains the pipeline stage by stage with a real worked example, so the engineering is visible to any visitor even though execution stays locked down. Unlike the rest of the site, Launchpad needs a live backend (`api/launchpad_routes.py`, in-memory job state) and isn't deployed publicly today; see the Architecture section.

*(Screenshot pending: the page is gated behind an admin key.)*

---

## 🤖 Ask the Data

The Corpus Explorer queries the complete public signal corpus underlying this analysis: GitHub stars, Google Trends, HN threads, and web coverage from openai.com, anthropic.com, and major tech publications via Crawl4AI and Common Crawl. Each result surfaces related documents sharing its launch event or signal source, computed deterministically from already-known metadata rather than an LLM-inferred relationship. Reddit data will be added once API access is approved.

**Well-suited questions**
- *How did the developer community on HN react to GPT-5 pricing in the week after launch?*
- *What language patterns distinguish durable adoption from transient hype across launches?*
- *What other documents in the corpus share the Gemini 3 Pro launch narrative?*

**Poorly suited questions**
- *What is the exact stars-per-week lift for Claude Opus 4?* → use the DiD page
- *What happened before 2023 or after early 2026?* → outside the corpus window

---

## 🏗️ Architecture

```
 Signal Collection (weekly / monthly cron)
 ┌──────────────┐  ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────────┐
 │ GitHub REST  │  │ Google Trends    │  │ HN Algolia API   │  │ Crawl4AI /           │
 │ API          │  │ (pytrends)       │  │                  │  │ Common Crawl         │
 │ stars, forks │  │ interest index   │  │ weekly HN posts  │  │ web coverage         │
 └──────┬───────┘  └────────┬─────────┘  └────────┬─────────┘  └──────────┬───────────┘
        │                   │                      │                        │
        └───────────────────┴──────────────────────┴────────────────────────┘
                                          │
                              ┌───────────▼────────────┐
                              │  LightRAG Ingest       │
                              │  14 narrative docs     │
                              │  launch annotations    │
                              └───────────┬────────────┘
                                          │
                    ┌─────────────────────▼──────────────────────┐
                    │           Supabase (pgvector)               │
                    │  PGKVStorage · PGVectorStorage · NetworkX   │
                    └──────────────┬─────────────────────────────┘
                                   │
          ┌────────────────────────┼───────────────────────────┐
          │                        │                           │
 ┌────────▼────────┐    ┌──────────────────────┐    ┌──────────▼──────────┐
 │ Causal Models   │    │ scripts/             │    │ Modal Corpus        │
 │ did.py          │    │ build_static_api.py  │    │ Explorer            │
 │ causal_impact.py│    │  → public/data-api/  │    │ POST /search        │
 │ synthetic_      │    │    results/*/*.json  │    │ (serverless)        │
 │ control.py      │    │    events.json       │    │                     │
 │ × events.json   │    │    signals/*.json    │    │                     │
 └────────┬────────┘    │    summary.json      │    └──────────┬──────────┘
          │ JSON results │  (committed to repo, │               │
          │              │  served as static    │               │
          │              │  files, no live      │               │
          │              │  backend process)     │               │
          │              └──────────┬───────────┘               │
          └─────────────┐          │            ┌──────────────┘
                        │          │            │
                   ┌────▼──────────▼────────────▼────┐
                   │     React / Vite Frontend        │
                   │     Vercel (Brotli + immutable   │
                   │     cache, lazy-loaded chunks)   │
                   └─────────────────────────────────┘
```

`api/main.py` (FastAPI) still exists and still exposes `/api/results/*`, `/api/events`, `/api/signals/*`, and `/api/summary` for local development and for parity and reference, but it's no longer what the deployed site talks to. Railway's free trial expired and this project isn't moving to a paid plan, so keeping the public site dependent on a live Python process there was a standing outage risk, and for a stretch, an actual one (see `git log` for the migration). Every one of those routes is a pure function of files already committed to the repo, so `scripts/build_static_api.py` pre-renders them once into `public/data-api/`, which Vercel serves as plain static files alongside the rest of the built site: free, with no cold start, and nothing that can pause. Re-run that script and commit its output after any change to `data/*.json`, `data/*.csv`, or `events.json`. Launchpad (`/launchpad`) is the one part of this project that genuinely needs a live, stateful server (background jobs, in-memory job state), and it isn't migrated by this change; it isn't deployed publicly today.

**Event registry:** `events.json` at the repo root is the single source of truth for every launch this app knows about. `config.py` loads and validates it at import time and derives every other launch-related constant (`LAUNCHES`, `EVENT_REPOS`, `SC_DONOR_POOLS`, etc.) from it. It currently holds 3 fully-configured launches, Claude Opus 4, GPT-5, and Gemini 3 Pro (the 3 selectable in the dropdowns today), plus 7 name-and-date-only entries for real launches that have shipped since this project was built: DeepSeek V4 Pro, Claude Fable 5, GLM-5.2, Kimi K3, GPT-5.6, the combined Gemini 3.6 Flash family, and Claude Opus 5. These appear in `GET /api/events` but not in the page dropdowns yet, since they have no `series` block (no GitHub repo, Trends term, or HN term configured) and therefore no collected data or precomputed results.

Backfilling one is a data-collection-and-precompute step, not a code change: add its `series` entries to `events.json`, rerun the 3 collectors and the 3 analysis scripts' `run(launch_slug=...)`, then rerun `python scripts/build_static_api.py` and commit its output so the deployed static site picks it up. It becomes selectable automatically.

---

## ⚙️ Run Locally

**Prerequisites:** Python 3.11, Node.js 18+, a Supabase project (free tier), an OpenRouter API key.

### 1. Clone and set up Python environment

```bash
git clone https://github.com/akstrek/clivo-ai-launch-impact-study.git
cd clivo-ai-launch-impact-study
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

`requirements.txt` is the full pip freeze this project was developed against (LightRAG, Modal, Supabase client, pytrends, etc.): install it for the complete local workflow below (collectors → causal models → API → LightRAG ingest). Two leaner alternatives exist for narrower use cases and aren't meant to replace it locally:

| File                    | Scope                                                              | Used by |
|--------------------------|--------------------------------------------------------------------|---------|
| `requirements.txt`       | Full freeze, everything in this guide                              | Local dev (this guide) |
| `requirements-api.txt`   | `fastapi`, `uvicorn`, `pandas`, `numpy`, `statsmodels`, `scipy`, `matplotlib`, `pydantic`, `requests`, `pytrends`, `python-dotenv`, pinned to the same versions as `requirements.txt` | Running `api/main.py` locally (trims LightRAG/Modal/Supabase deps the API never imports at request time); no longer used by any production deploy, see the architecture note above. `requests`/`pytrends` are needed because `api/main.py` mounts the Launchpad router, which transitively imports the collector scripts |
| `requirements-ci.txt` + `requirements-dev.txt` | Same core set as `requirements-api.txt` plus `httpx`/`pytest`, unpinned | GitHub Actions CI only (`.github/workflows/ci.yml`), installed alongside `requirements-dev.txt` |

`requirements-api.txt` was verified with a fresh-venv install and `uvicorn api.main:app` smoke test of `/api/health`, `/api/summary`, `/api/results/*`, and `/api/signals/*`.

### 2. Configure environment

Copy the LightRAG corpus env template and fill in your credentials:

```bash
copy lightrag-corpus\.env.example lightrag-corpus\.env
```

```
SUPABASE_URL=aws-1-ap-south-1.pooler.supabase.com
SUPABASE_PORT=5432
SUPABASE_USER=postgres.<your-project-ref>
SUPABASE_PASSWORD=<your-password>
SUPABASE_DB=postgres
OPENROUTER_API_KEY=<your-key>
LLM_MODEL=nvidia/nemotron-3-super-120b-a12b:free
EMBEDDING_MODEL=nvidia/llama-nemotron-embed-vl-1b-v2:free
```

This repo's own Python side reads two more (optional) env vars, both defined in `config.py`:

| Variable            | Purpose                                                                 | Default when unset |
|----------------------|--------------------------------------------------------------------------|---------------------|
| `CLIVO_CORPUS_DIR`  | Path to your local checkout of the sibling `lightrag-corpus` repo (used by `api/main.py`, `lightrag_ingest.py`, `scripts/check_supabase.py`) | `../AI_Projects/lightrag-corpus` relative to this repo; set this if your checkout lives elsewhere, or `/api/query` returns 503 |
| `CLIVO_END_DATE`    | End date (`YYYY-MM-DD`) for `trends_signals.py` / `hn_signals.py` re-runs | Today's date (`datetime.now()`); a plain re-run without this set always pulls through the latest available week, so re-running the collectors is **not** reproducible byte-for-byte against the committed CSVs unless you pin this explicitly to the date they were last generated |

To try Launchpad locally (step 5 below starts its backend), also set these; see `.env.example` for the full comments:

| Variable              | Purpose                                                                 | Default when unset |
|------------------------|--------------------------------------------------------------------------|---------------------|
| `LAUNCHPAD_API_KEY`   | Shared secret the `/launchpad` page prompts for (`X-Launchpad-Key` header) | Every `/api/launchpad/*` call 401s; generate one with `python -c "import secrets; print(secrets.token_urlsafe(32))"` |
| `GITHUB_PUBLISH_TOKEN`, `GITHUB_PUBLISH_REPO`, `GITHUB_PUBLISH_BRANCH` | Write-scoped GitHub PAT + target repo/branch for Publish/Unpublish (`github_publish.py`) | You can browse and review onboarding jobs without these, but Publish/Unpublish fail with a clear "not configured" error |

### 3. Collect signals and run causal models

```bash
python github_signals.py
python trends_signals.py
python hn_signals.py
python data_check.py
python did.py
python causal_impact.py
python synthetic_control.py
```

### 4. Ingest into LightRAG (optional, corpus explorer)

```bash
python lightrag_ingest.py
```

> **Reddit API note:** Reddit signal collection is not yet implemented. Once you obtain OAuth2 credentials from [reddit.com/prefs/apps](https://www.reddit.com/prefs/apps), add `REDDIT_CLIENT_ID` and `REDDIT_CLIENT_SECRET` to the env file. A `reddit_signals.py` collector will be added in a future release.

### 5. Start the FastAPI backend (optional)

The Dashboard/DiD/CausalImpact/SyntheticControl pages read pre-rendered static JSON from `public/data-api/` (served by Vite's dev server the same way it serves `public/favicon.svg`), so they work without this step. Only start the backend if you're working on Launchpad (`/launchpad`, needs `/api/launchpad/*`) or the LightRAG corpus query endpoint:

```bash
venv\Scripts\uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
```

### 6. Start the frontend

```bash
npm install
copy .env.example .env
npm run dev
```

`.env.example` documents the `VITE_*` variables the frontend reads via `import.meta.env`, plus one server-side-only variable for the `api/` Vercel functions:

| Variable                  | Purpose                                                              | Empty behavior                                  |
|----------------------------|----------------------------------------------------------------------|--------------------------------------------------|
| `VITE_MODAL_SEARCH_URL`    | Modal corpus search endpoint                                         | Corpus page shows "Corpus service not configured" instead of a fake "0 documents matched" |
| `TAVILY_API_KEY`           | Tavily API key for the Corpus page's live web search (read server-side by `api/web-search.ts`, never shipped to the browser; not a `VITE_*` var) | Web search panel shows a 503 "not configured" message; the corpus search itself is unaffected |
| `VITE_API_URL`             | Where the Launchpad frontend sends `/api/launchpad/*` requests (`src/lib/launchpadApi.ts`), unrelated to the rest of the site, which reads static JSON instead, see Architecture | Defaults to `http://localhost:8000` in dev; only needed for a real deploy of Launchpad's own backend |

**`VITE_*` vars are baked into the client bundle at build time, so redeploy Vercel after changing them**; they can't be updated at runtime like a server-side env var. `TAVILY_API_KEY` is optional (leave unset to disable live web search) and only takes effect under `vercel dev`; plain `npm run dev` (Vite) doesn't execute Vercel serverless functions.

Open [http://localhost:3000](http://localhost:3000).

### 7. Run tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

The suite covers the FastAPI routes, including the per-launch `/api/results/{method}/{launch}` and `/api/plots/{method}/{launch}` routes (`TestClient`, no server needed), `_event_label`, JSON schema contracts across all 9 method×launch result combinations, pure-function smoke tests for the DiD/CausalImpact/Synthetic Control statistics, and a consistency check pinning `modal_corpus.py`'s standalone `launch_event` filter keys against `config.LAUNCHES` (see `config.py`'s module docstring for why `modal_corpus.py` doesn't import `config.py` directly): 75 tests, no network calls. GitHub Actions (`.github/workflows/ci.yml`) runs the same suite plus `data_check.py` (127 checks, including safety checks over the 7 name-and-date-only stub launches in the event registry) and a frontend `tsc --noEmit` + build on every push and PR.

---

## ⚠️ Known Limitations

**Parallel trends assumption (DiD)**
The DiD estimate is unbiased only if treatment and control would have followed the same trend without the launch. The assumption is tested via a placebo pre-trend regression (p = 0.62 for the Claude Opus 4 default, which passed), but it can't be proven. The fixed control repo (`mistralai/client-python`) passes this check for the Claude Opus 4 default; the GPT-5 and Gemini 3 Pro dropdown options currently fail it (a divergent pre-period slope in the *treated* repo, not control contamination; see the DiD page's robustness banner when you switch launches).

**Google Trends co-normalization**
Trends data is co-normalized within each batch: if one term hits 100, all others are rescaled relative to it. Level-OLS on Trends is therefore unidentified. First-differencing removes this artifact but reduces statistical power because it discards level information.

**Small synthetic control donor pool**
Each launch has only four donors after a contamination audit excludes any candidate whose own HN activity spiked around its own launch date (e.g. Claude and GPT-5 are each excluded from other launches' donor pools for this reason). With four donors, permutation inference can only achieve a minimum p-value of 0.20 regardless of effect size.

**Synthetic control convex-hull limitation**
The treated term's pre-period HN post level is higher than any individual donor's, so a raw-level synthetic control, constrained to a convex combination (`W ≥ 0, ΣW = 1`), can never reach it. For the Gemini 3 Pro default, the optimizer collapses onto the single highest-level donor (**DeepSeek**, weight 1.0) and still underfits badly (relative MSPE 4.3729, 87× the <5% target). Fitting on each unit's demeaned pre-period trajectory instead (then adding back an intercept) fixes the degenerate weights (equal 0.25 across all 4 donors) and roughly 10x's the fit quality (relative MSPE 0.4416), but it still doesn't clear the <5% gate, so even the better-fitting variant is reported as "suggestive," not "durable." Both variants are saved in full under `variants.level` / `variants.demeaned` in the results JSON.

**Signal endogeneity**
GitHub stars, HN posts, and search interest can be influenced by marketing spend, press coverage, and community campaigns, not only by product quality. The causal estimates reflect the total reduced-form effect of the launch event, not the product effect in isolation.

**Corpus window**
The LightRAG corpus covers public signals from January 2023 to April 2026. Events outside this window cannot be queried.

---

## 🔮 Future Improvements

- **Reddit signal:** community sentiment from r/MachineLearning, r/LocalLLaMA, and r/ChatGPT once API access is approved
- **npm and PyPI download counts:** package-level adoption signal complementing GitHub stars
- **Panel DiD:** pool all three launches into a single staggered treatment DiD (Callaway-Sant'Anna estimator) for a unified effect estimate
- **Longer corpus window:** extend to 2022 to capture GPT-3.5 and early Claude releases as baseline
- **Confidence intervals on SC:** bootstrap the SLSQP weights to produce empirical CIs on the synthetic counterfactual
- **Live signal refresh:** a scheduled GitHub Actions workflow to re-run signal collectors, regenerate `public/data-api/` via `scripts/build_static_api.py`, and commit the update weekly

---

<div align="center">

Built as part of an AI product analytics portfolio.

[Portfolio](https://akstrek.github.io) · [Issues](https://github.com/akstrek/clivo-ai-launch-impact-study/issues)

</div>
