/**
 * Clivo API Client — wired to FastAPI backend + Modal corpus endpoints.
 */

import { SearchResponse, WebSearchResponse, EventsResponse } from '@/types';

// In a production build, an unset VITE_API_URL must NOT silently fall back to
// localhost — that would fetch a URL that can never resolve for a real visitor
// and (worse) could same-origin-relative-POST somewhere unexpected. Only dev
// builds get the localhost convenience default. `import.meta.env.X` is accessed
// directly (not via an intermediate variable) so Vite statically replaces each
// property at build time and the unreachable dev-only branch is dead-code
// eliminated from the production bundle.
const API_URL: string =
  (import.meta as any).env?.VITE_API_URL ??
  ((import.meta as any).env?.PROD ? '' : 'http://localhost:8000');
const MODAL_SEARCH_URL: string = (import.meta as any).env?.VITE_MODAL_SEARCH_URL ?? '';

export const API_CONFIGURED = API_URL !== '';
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

function requireApiConfigured() {
  if (!API_CONFIGURED) {
    throw new Error('Results API not configured (VITE_API_URL missing)');
  }
}

export const fetchDidResults = (launch: string) => {
  requireApiConfigured();
  return fetchJSON(`${API_URL}/api/results/did/${launch}`);
};

export const fetchCausalImpactResults = (launch: string) => {
  requireApiConfigured();
  return fetchJSON(`${API_URL}/api/results/causal-impact/${launch}`);
};

export const fetchSyntheticControlResults = (launch: string) => {
  requireApiConfigured();
  return fetchJSON(`${API_URL}/api/results/synthetic-control/${launch}`);
};

export const fetchSignal = (product: string, signal: string) => {
  requireApiConfigured();
  return fetchJSON(`${API_URL}/api/signals/${product}/${signal}`);
};

export const fetchSummary = () => {
  requireApiConfigured();
  return fetchJSON(`${API_URL}/api/summary`);
};

/** Every configured launch event (real + dataless stubs), with a per-method
 * availability flag. Fetched once on mount by the DiD/CausalImpact/SyntheticControl
 * pages to build each page's launch dropdown -- see /api/events in api/main.py. */
export const fetchEvents = (): Promise<EventsResponse> => {
  requireApiConfigured();
  return fetchJSON(`${API_URL}/api/events`);
};

export const fetchHealth = () => {
  requireApiConfigured();
  return fetchJSON(`${API_URL}/api/health`);
};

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

