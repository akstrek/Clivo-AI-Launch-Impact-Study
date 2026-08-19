/**
 * Clivo API Client — results/signals/events/summary are pre-rendered static
 * JSON (see scripts/build_static_api.py) served straight from Vercel's
 * public/data-api/ directory, not a live backend. Railway's trial expired
 * and every one of these routes is a pure function of files already
 * committed to the repo, so there is nothing for a live process to compute
 * that isn't just as correct pre-computed once at commit time. Only the
 * Modal corpus explorer and the Tavily web-search function remain live
 * services, because they answer arbitrary queries a static file can't.
 */

import { SearchResponse, WebSearchResponse, EventsResponse } from '@/types';

const STATIC_API_BASE = '/data-api';
const MODAL_SEARCH_URL: string = (import.meta as any).env?.VITE_MODAL_SEARCH_URL ?? '';

export const MODAL_CONFIGURED = MODAL_SEARCH_URL !== '';

const TIMEOUT_MS = 10_000;
// The Modal corpus explorer runs LightRAG + a live Postgres/embedding call and
// scales to zero after 5 minutes idle (see modal_corpus.py scaledown_window=300).
// A cold start alone measured ~55-60s in production, so the 10s results-API
// timeout would abort every cold query. Give corpus calls much more headroom.
const MODAL_TIMEOUT_MS = 90_000;

const ok = (r: Response, url: string) => {
  if (!r.ok) throw new Error(`${r.status} ${r.statusText} — ${url}`);
  return r;
};

/** fetch() wrapped with an AbortController timeout and a descriptive error on non-2xx/timeout. */
async function fetchJSON<T = any>(url: string, init?: RequestInit, timeoutMs: number = TIMEOUT_MS): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const r = await fetch(url, { ...init, signal: controller.signal });
    return await ok(r, url).json();
  } catch (e: any) {
    if (e?.name === 'AbortError') {
      throw new Error(`Request timed out after ${timeoutMs / 1000}s — ${url}`);
    }
    throw e;
  } finally {
    clearTimeout(timer);
  }
}

export const fetchDidResults = (launch: string) =>
  fetchJSON(`${STATIC_API_BASE}/results/did/${launch}.json`);

export const fetchCausalImpactResults = (launch: string) =>
  fetchJSON(`${STATIC_API_BASE}/results/causal-impact/${launch}.json`);

export const fetchSyntheticControlResults = (launch: string) =>
  fetchJSON(`${STATIC_API_BASE}/results/synthetic-control/${launch}.json`);

export const fetchSignal = (product: string, signal: string) =>
  fetchJSON(`${STATIC_API_BASE}/signals/${product}/${signal}.json`);

export const fetchSummary = () => fetchJSON(`${STATIC_API_BASE}/summary.json`);

/** Every configured launch event (real + dataless stubs), with a per-method
 * availability flag. Fetched once on mount by the DiD/CausalImpact/SyntheticControl
 * pages to build each page's launch dropdown -- pre-rendered from /api/events'
 * exact logic, see scripts/build_static_api.py. */
export const fetchEvents = (): Promise<EventsResponse> =>
  fetchJSON(`${STATIC_API_BASE}/events.json`);

export const searchCorpus = (query: string, filters: Record<string, string | null>): Promise<SearchResponse> => {
  if (!MODAL_CONFIGURED) {
    return Promise.reject(new Error('Corpus service not configured (VITE_MODAL_SEARCH_URL missing)'));
  }
  return fetchJSON<SearchResponse>(
    MODAL_SEARCH_URL,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, filters }),
    },
    MODAL_TIMEOUT_MS
  );
};

// Tavily (via our own api/web-search.ts Vercel function) is fast — this is
// generous headroom, not the 90s the Modal corpus service needs. Same-origin
// relative path: unlike the genuinely separate Modal service, frontend and
// this serverless function share a domain in production, so no VITE_* URL
// env var is needed (and none exists to gate a *_CONFIGURED check on — the
// "not configured" case is instead a structured 503 the function itself
// returns when TAVILY_API_KEY is unset server-side; see api/web-search.ts).
const WEB_SEARCH_TIMEOUT_MS = 20_000;

/**
 * Live web search, fired in parallel with (not as a fallback for)
 * `searchCorpus`. `launchEvent`, when given, should be the human-readable
 * label (e.g. "GPT-5"), not the filter slug — Corpus.tsx resolves that via
 * FilterSidebar's LAUNCH_EVENTS before calling this.
 */
export const searchWeb = async (query: string, launchEvent?: string | null): Promise<WebSearchResponse> => {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), WEB_SEARCH_TIMEOUT_MS);
  try {
    const r = await fetch('/api/web-search', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, launchEvent: launchEvent ?? null }),
      signal: controller.signal,
    });

    let body: any;
    try {
      body = await r.json();
    } catch {
      // e.g. Vite's dev server returns its index.html (not JSON) for
      // /api/web-search when running plain `npm run dev` without
      // `vercel dev` — this route only exists as a real Vercel Function
      // in production or under `vercel dev`. Surface that plainly instead
      // of a cryptic "Unexpected token '<'" JSON parse error.
      throw new Error(`Web search endpoint unreachable — got a non-JSON response (${r.status} ${r.statusText})`);
    }

    if (!r.ok) {
      throw new Error(body?.error ?? `${r.status} ${r.statusText} — /api/web-search`);
    }
    return body as WebSearchResponse;
  } catch (e: any) {
    if (e?.name === 'AbortError') {
      throw new Error(`Web search timed out after ${WEB_SEARCH_TIMEOUT_MS / 1000}s`);
    }
    throw e;
  } finally {
    clearTimeout(timer);
  }
};

