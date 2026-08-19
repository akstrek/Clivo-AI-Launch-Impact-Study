"""
tests/test_api.py
------------------
FastAPI route tests using TestClient(app), exercised against the REAL
committed data/ files (no mocking) -- this doubles as a data-presence gate:
if a results JSON or a signal CSV goes missing from the repo, these tests
fail the same way api/main.py's routes would (still used locally and by
Launchpad; the deployed public site instead reads pre-rendered static JSON,
see scripts/build_static_api.py).

The /api/query tests are guarded: on the dev machine, the sibling
`../lightrag-corpus` repo exists and api.main imports it at module load time,
so `api.main._corpus` is not None locally -- but in CI (and on a fresh clone)
it won't exist. Those tests only assert the corpus-absent behavior when
`api.main._corpus is None`, and skip otherwise, per the plan's edge case.
"""

import pytest
from fastapi.testclient import TestClient

import api.main as api_main
import config

client = TestClient(api_main.app)

METHODS = ["did", "causal-impact", "synthetic-control"]
LAUNCHES = list(config.LAUNCHES)  # ["claude-opus-4", "gpt-5", "gemini-3-pro"]


# ---------------------------------------------------------------------------
# /api/health
# ---------------------------------------------------------------------------


def test_health():
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "timestamp" in body


# ---------------------------------------------------------------------------
# /api/results/{method}/{launch}
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("launch", LAUNCHES)
def test_results_valid_method_and_launch(method, launch):
    resp = client.get(f"/api/results/{method}/{launch}")
    assert resp.status_code == 200
    body = resp.json()
    assert isinstance(body, dict)
    assert "method" in body


def test_results_unknown_method_404():
    resp = client.get("/api/results/nope/claude-opus-4")
    assert resp.status_code == 404


def test_results_unknown_launch_404():
    resp = client.get("/api/results/did/nope-launch")
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# /api/signals/{product}/{signal}
# ---------------------------------------------------------------------------


def test_signals_github_weekly():
    resp = client.get("/api/signals/anthropic-sdk/github")
    assert resp.status_code == 200
    body = resp.json()
    series = body["series"]
    assert len(series) > 0
    for row in series:
        assert {"week", "forks_added", "event"} <= row.keys()
    launch_rows = [r for r in series if r["event"] == "launch_week"]
    assert len(launch_rows) == 1


def test_signals_trends_monthly():
    resp = client.get("/api/signals/chatgpt/trends")
    assert resp.status_code == 200
    body = resp.json()
    series = body["series"]
    assert len(series) > 0
    launch_rows = [r for r in series if r["event"] == "launch_month"]
    assert len(launch_rows) == 1


def test_signals_wrong_signal_for_product_400():
    # anthropic-sdk's data source is 'github', not 'hn'
    resp = client.get("/api/signals/anthropic-sdk/hn")
    assert resp.status_code == 400


def test_signals_unknown_product_404():
    resp = client.get("/api/signals/unknown/github")
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# /api/events
# ---------------------------------------------------------------------------


def test_events():
    resp = client.get("/api/events")
    assert resp.status_code == 200
    body = resp.json()

    # 10 total: 3 real launches (claude-opus-4, gpt-5, gemini-3-pro) + 7
    # name+date-only stubs (Phase 2 backfill list). The 4 evergreen (no-date)
    # registry products (mistralai-client, llama, mistral, deepseek) are NOT
    # launch events and must not appear here.
    assert body["n_events"] == 10
    events = body["events"]
    assert len(events) == 10

    for e in events:
        assert {"slug", "name", "date", "availability"} <= e.keys()
        assert set(e["availability"]) == {"did", "causal-impact", "synthetic-control"}

    real_launches = {"claude-opus-4", "gpt-5", "gemini-3-pro"}
    by_slug = {e["slug"]: e for e in events}
    assert set(by_slug) & real_launches == real_launches

    for slug in real_launches:
        assert all(by_slug[slug]["availability"].values()), (
            f"{slug} should be available for all 3 methods (real, precomputed launch)"
        )

    stub_slugs = set(by_slug) - real_launches
    assert len(stub_slugs) == 7
    for slug in stub_slugs:
        assert not any(by_slug[slug]["availability"].values()), (
            f"{slug} is a name+date-only stub -- no method should show available"
        )


# ---------------------------------------------------------------------------
# /api/summary
# ---------------------------------------------------------------------------


def test_summary():
    resp = client.get("/api/summary")
    assert resp.status_code == 200
    body = resp.json()
    assert body["n_launches"] == 3
    launches = body["launches"]
    assert len(launches) == 3

    for entry in launches:
        assert "lift" in entry
        assert "significant" in entry
        assert "durable" in entry
        assert "rank_by_lift" in entry

    ranks = sorted(e["rank_by_lift"] for e in launches)
    assert ranks == list(range(1, len(launches) + 1))

    # Plan #1/#3 additions the frontend/API now depend on
    ci_entry = next(e for e in launches if e["method"].startswith("CausalImpact"))
    assert "model_quality_pass" in ci_entry

    sc_entry = next(e for e in launches if e["method"] == "Synthetic Control")
    assert "verdict" in sc_entry
    assert "mspe_pass" in sc_entry


# ---------------------------------------------------------------------------
# /api/query  (corpus-dependent -- guarded per plan edge case)
# ---------------------------------------------------------------------------


def test_query_503_when_corpus_absent():
    if api_main._corpus is not None:
        pytest.skip("corpus present locally")
    resp = client.post("/api/query", json={"question": "What happened at launch?"})
    assert resp.status_code == 503


def test_query_422_empty_question_when_corpus_present():
    if api_main._corpus is None:
        pytest.skip("corpus not available in this environment")
    resp = client.post("/api/query", json={"question": ""})
    assert resp.status_code == 422
