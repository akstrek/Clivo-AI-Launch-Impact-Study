<div align="center">

# AI Startup Incrementality Analyzer

**Does an AI product launch actually move the needle or just generate noise?**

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

This project applies three peer-reviewed causal inference methods to quantify the real-world impact of major AI product launches — Claude Opus 4, GPT-5 and Gemini 3 Pro — across GitHub, Google Trends and Hacker News signals. Unlike correlation-based dashboards, each method explicitly constructs a counterfactual: what would have happened without the launch. A LightRAG knowledge graph over the full signal corpus lets you interrogate the narrative behind the numbers.

---

## 🚀 Live Demo

**→ [clivo-ai-launch-impact-study.vercel.app](https://clivo-rouge.vercel.app/)**

> FastAPI backend on Railway · Corpus explorer on Modal · Embeddings and graph on Supabase pgvector

---

## 📐 Methods

Each method answers the same question — *what was the causal effect of the launch?* — but makes different assumptions and suits different data structures.

| Method | Page | Key Assumption | Signal Used | Formula | Alternatives Considered |
|--------|------|---------------|-------------|---------|------------------------|
| **Difference-in-Differences** | `/did` | Parallel trends: treatment and control would have moved together without the launch | GitHub Stars — `anthropics/anthropic-sdk-python` vs `mistralai/client-python` (control) | `ATT = (Ȳ₁ₚₒₛₜ − Ȳ₁ₚᵣₑ) − (Ȳ₀ₚₒₛₜ − Ȳ₀ₚᵣₑ)` | Interrupted time series rejected — no clean control group without DiD |
| **Causal Impact (First-Diff OLS)** | `/causal-impact` | Covariates (Claude AI and Gemini AI Trends) predict ChatGPT's trajectory in the absence of GPT-5 | Google Trends interest index (0–100) for ChatGPT | `Δyₜ = α + βΔXₜ + εₜ` — counterfactual reconstructed as `y_T0 + Σ(β̂ΔXₜ)` | Level OLS rejected — Google Trends co-normalization makes covariate relationships unidentified when one term dominates at 100 |
| **Synthetic Control** | `/synthetic-control` | A weighted mix of donor products mimics the treated unit pre-launch | HN weekly post count for Gemini vs donor pool (GPT-5, Llama, Mistral, DeepSeek) | `min_W \|\|X_Gemini − X_donors · W\|\|²` subject to `W ≥ 0, ΣW = 1` | DiD rejected for HN — no single clean control; Bayesian SCM rejected due to small donor pool |

### Why these three methods?

Each covers a failure mode of the others. DiD needs a control group. CausalImpact needs covariates. Synthetic Control needs neither — just pre-launch fit. Running all three on different signals is a robustness check: if all three point to a durable lift, it is credible.

---

## 📊 Key Results

| Launch | Method | Signal | Effect Estimate | Week-1 Gap | Week-12 Gap | Durable? | Significant? |
|--------|--------|--------|----------------|-----------|------------|---------|-------------|
| Claude Opus 4 (May 2025) | Diff-in-Differences | GitHub Stars | +14.78 stars/wk | — | +18.0 stars | ✅ Yes | ✅ p < 0.001 |
| GPT-5 (Aug 2025) | Causal Impact OLS | Google Trends | −29.59 index pts | +1.7 pts | −42.5 pts | ✅ Yes | ✅ CI excludes 0 |
| Gemini 3 Pro (Nov 2025) | Synthetic Control | HN Posts | +44.0 posts/wk | +90 posts | +51 posts | ✅ Yes | ✅ Top-ranked |

> **Note on GPT-5 Trends sign:** The negative estimate reflects that ChatGPT's Google Trends index *fell relative to its predicted trajectory* — the GPT-5 launch shifted search share toward other queries (Gemini, Claude) that surged in the same period, compressing ChatGPT's relative index.

---

## 🖥️ Pages

### Dashboard
Aggregates lift estimates across all three models into a ranked summary table. HeroMetricCards show the largest lift, method and 95% CI at a glance. The Signal Explorer lets you plot any product-signal combination with the launch event marked.

![Dashboard](./screenshots/dashboard.png)

### DiD Page
Shows the treatment vs control GitHub star trajectory relative to launch week, and the per-week treatment effect with 95% CI band. A robustness banner reports whether the parallel trends assumption holds (p-value from a placebo pre-trend regression).

![DiD](./screenshots/did.png)

### Causal Impact Page
Three stacked charts: observed vs counterfactual interest index, pointwise monthly effect and cumulative effect. The sidebar table gives month-1, month-4 and mean effects with CI. Placebo test on Claude AI (not significant — PASS) validates the model.

![Causal Impact](./screenshots/causal_impact.png)

### Synthetic Control Page
Plots Gemini's actual HN post count against the Llama-anchored synthetic (SLSQP optimizer weight = 1.0 on Llama). Effect milestone tiles show week-1, week-4 and week-12 gaps. Permutation inference across all donor placebos gives the p-value.

![Synthetic Control](./screenshots/synthetic_control.png)

### Corpus Explorer
Semantic search over the full signal corpus (GitHub, Google Trends, HN, web) powered by LightRAG on Supabase pgvector. Filter by launch event, signal source, time window or sentiment. Click any entity chip to traverse the knowledge graph and surface related products, pricing events and community reactions.

![Corpus Explorer](./screenshots/corpus.png)


---

## 🤖 Ask the Data

The Corpus Explorer queries the complete public signal corpus underlying this analysis — GitHub stars, Google Trends, HN threads and web coverage from openai.com, anthropic.com and major tech publications via Crawl4AI and Common Crawl. The graph layer captures entity relationships between products, pricing events, sentiment shifts and launch timing, surfacing connections that pure vector search would miss. Reddit data will be added once API access is approved.

**Well-suited questions**
- *How did the developer community on HN react to GPT-5 pricing in the week after launch?*
- *What language patterns distinguish durable adoption from transient hype across launches?*
- *Which entities cluster around the Gemini 3 Pro launch narrative?*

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
 ┌────────▼────────┐    ┌──────────▼──────────┐    ┌──────────▼──────────┐
 │ Causal Models   │    │ FastAPI Backend      │    │ Modal Corpus        │
 │ did.py          │    │ Railway              │    │ Explorer            │
 │ causal_impact.py│    │ /api/results/*       │    │ POST /search        │
 │ synthetic_      │    │ /api/signals/*       │    │ POST /entities      │
 │ control.py      │    │ /api/summary         │    │ (serverless)        │
 └────────┬────────┘    └──────────┬──────────┘    └──────────┬──────────┘
          │ JSON results            │                           │
          └─────────────┐          │            ┌──────────────┘
                        │          │            │
                   ┌────▼──────────▼────────────▼────┐
                   │     React / Vite Frontend        │
                   │     Vercel (Brotli + immutable   │
                   │     cache, lazy-loaded chunks)   │
                   └─────────────────────────────────┘
```

---

## ⚙️ Run Locally

**Prerequisites:** Python 3.11, Node.js 18+, a Supabase project (free tier), an OpenRouter API key.

### 1 — Clone and set up Python environment

```bash
git clone https://github.com/akstrek/clivo-ai-launch-impact-study.git
cd clivo-ai-launch-impact-study
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

### 2 — Configure environment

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

### 3 — Collect signals and run causal models

```bash
python github_signals.py
python trends_signals.py
python hn_signals.py
python data_check.py
python did.py
python causal_impact.py
python synthetic_control.py
```

### 4 — Ingest into LightRAG (optional — corpus explorer)

```bash
python lightrag_ingest.py
```

> **Reddit API note:** Reddit signal collection is not yet implemented. Once you obtain OAuth2 credentials from [reddit.com/prefs/apps](https://www.reddit.com/prefs/apps), add `REDDIT_CLIENT_ID` and `REDDIT_CLIENT_SECRET` to the env file. A `reddit_signals.py` collector will be added in a future release.

### 5 — Start the FastAPI backend

```bash
venv\Scripts\uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
```

### 6 — Start the frontend

```bash
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000).

---

## ⚠️ Known Limitations

**Parallel trends assumption (DiD)**
The DiD estimate is unbiased only if treatment and control would have followed the same trend without the launch. The assumption is tested via a placebo pre-trend regression (p = 0.89 — passed), but it cannot be proven.

**Google Trends co-normalization**
Trends data is co-normalized within each batch: if one term hits 100, all others are rescaled relative to it. Level-OLS on Trends is therefore unidentified. First-differencing removes this artifact but reduces statistical power because it discards level information.

**Small synthetic control donor pool**
Only four donors were available after removing Claude (which had its own independent Nov 2025 launch event). With four donors, permutation inference can only achieve a minimum p-value of 0.20 regardless of effect size.

**Signal endogeneity**
GitHub stars, HN posts and search interest can be influenced by marketing spend, press coverage and community campaigns — not only by product quality. The causal estimates reflect the total reduced-form effect of the launch event, not the product effect in isolation.

**Corpus window**
The LightRAG corpus covers public signals from January 2023 to April 2026. Events outside this window cannot be queried.

---

## 🔮 Future Improvements

- **Reddit signal** — community sentiment from r/MachineLearning, r/LocalLLaMA and r/ChatGPT once API access is approved
- **npm and PyPI download counts** — package-level adoption signal complementing GitHub stars
- **Panel DiD** — pool all three launches into a single staggered treatment DiD (Callaway-Sant'Anna estimator) for a unified effect estimate
- **Longer corpus window** — extend to 2022 to capture GPT-3.5 and early Claude releases as baseline
- **Confidence intervals on SC** — bootstrap the SLSQP weights to produce empirical CIs on the synthetic counterfactual
- **Live signal refresh** — scheduled Railway cron jobs to re-run signal collectors and update JSON results weekly

---

<div align="center">

Built as part of an AI product analytics portfolio.

[Portfolio](https://akstrek.github.io) · [Issues](https://github.com/akstrek/clivo-ai-launch-impact-study/issues)

</div>
