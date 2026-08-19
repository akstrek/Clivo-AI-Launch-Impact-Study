/**
 * Launchpad API client — talks to the admin-gated `/api/launchpad/*` FastAPI
 * routes (api/launchpad_routes.py), separate from src/lib/api.ts because it
 * carries an entirely different concern (an authenticated admin action
 * surface) than the plain public reads the rest of the app does. Follows
 * src/lib/api.ts's `searchWeb()` pattern: a manual AbortController timeout
 * and defensive non-JSON-response parsing, rather than the simpler
 * `fetchJSON` primitive used for the public results endpoints.
 */

import { LaunchpadJob, LaunchpadOverrides } from '@/types';

// Launchpad is the one part of this app that still needs a live backend
// (stateful, in-memory job state -- see launchpad.py's module docstring),
// so it keeps its own VITE_API_URL resolution here even though src/lib/api.ts
// dropped its equivalent entirely once results/signals/events/summary moved
// to pre-rendered static JSON (see scripts/build_static_api.py). An unset
// VITE_API_URL must NOT silently fall back to localhost in a production
// build, since that can never resolve for a real visitor.
const API_URL: string =
  (import.meta as any).env?.VITE_API_URL ??
  ((import.meta as any).env?.PROD ? '' : 'http://localhost:8000');
const API_CONFIGURED = API_URL !== '';

const TIMEOUT_MS = 20_000;

function requireApiConfigured() {
  if (!API_CONFIGURED) {
    throw new Error('Results API not configured (VITE_API_URL missing)');
  }
}

// ---------------------------------------------------------------------------
// Key management
// ---------------------------------------------------------------------------

const KEY_STORAGE_KEY = 'launchpad_api_key';

/**
 * The Launchpad admin key, read from sessionStorage. This is a
 * SESSION-SCOPED CONVENIENCE ONLY, not a real security boundary: it's a
 * plain string sitting in this tab's sessionStorage and sent as a plain
 * header on every Launchpad request. Anything with script execution in this
 * origin can read it just like any other in-page value. The actual
 * authentication is the server-side `X-Launchpad-Key` compare (see
 * api/launchpad_auth.py) — this is just "don't make the operator retype
 * the key on every click within one browser tab."
 */
export function getLaunchpadKey(): string {
  try {
    return sessionStorage.getItem(KEY_STORAGE_KEY) ?? '';
  } catch {
    // sessionStorage unavailable (e.g. private-mode restrictions) -- treat
    // as "no key stored" rather than throwing.
    return '';
  }
}

export function setLaunchpadKey(key: string): void {
  try {
    sessionStorage.setItem(KEY_STORAGE_KEY, key);
  } catch {
    // Best-effort only -- if storage isn't available the key simply won't
    // persist across reloads, which is a degraded experience, not a crash.
  }
}

// ---------------------------------------------------------------------------
// fetch primitive
// ---------------------------------------------------------------------------

async function launchpadFetch<T = any>(path: string, init?: RequestInit, timeoutMs: number = TIMEOUT_MS): Promise<T> {
  requireApiConfigured();
  const url = `${API_URL}${path}`;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const r = await fetch(url, {
      ...init,
      headers: {
        ...(init?.headers ?? {}),
        'X-Launchpad-Key': getLaunchpadKey(),
      },
      signal: controller.signal,
    });

    let body: any;
    try {
      body = await r.json();
    } catch {
      throw new Error(`Launchpad endpoint returned a non-JSON response (${r.status} ${r.statusText}) from ${url}`);
    }

    if (!r.ok) {
      // FastAPI's HTTPException bodies are `{"detail": "..."}`, not `{"error": "..."}"`
      // (that shape is specific to our own api/web-search.ts function): check both.
      throw new Error(body?.detail ?? body?.error ?? `${r.status} ${r.statusText} from ${url}`);
    }
    return body as T;
  } catch (e: any) {
    if (e?.name === 'AbortError') {
      throw new Error(`Launchpad request timed out after ${timeoutMs / 1000}s calling ${url}`);
    }
    throw e;
  } finally {
    clearTimeout(timer);
  }
}

// ---------------------------------------------------------------------------
// Routes
// ---------------------------------------------------------------------------

export interface CreateLaunchpadCandidate {
  name: string;
  date: string;
  github_repo?: string;
  trends_term?: string;
  hn_term?: string;
  /** Defaults true server-side (api/launchpad_routes.py's CreateEventRequest)
   * if omitted -- passed explicitly by the caller regardless so the form's
   * toggle state is always authoritative. */
  auto_publish?: boolean;
}

export const createLaunchpadJob = (candidate: CreateLaunchpadCandidate): Promise<{ job_id: string; status: string }> =>
  launchpadFetch('/api/launchpad/events', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(candidate),
  });

export const listLaunchpadJobs = async (): Promise<LaunchpadJob[]> => {
  const res = await launchpadFetch<{ jobs: LaunchpadJob[] }>('/api/launchpad/events');
  return res.jobs;
};

export const getLaunchpadJob = (jobId: string): Promise<LaunchpadJob> =>
  launchpadFetch(`/api/launchpad/events/${encodeURIComponent(jobId)}`);

/** Re-runs precompute for the affected method(s) (and republishes if the job
 * was already `published`) -- the caller should re-fetch the job afterward
 * (e.g. via JobStatusPanel's poll/manual-refresh) to see the new result. */
export const applyLaunchpadOverride = async (jobId: string, overrides: LaunchpadOverrides): Promise<void> => {
  await launchpadFetch(`/api/launchpad/events/${encodeURIComponent(jobId)}/override`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ overrides }),
  });
};

export const publishLaunchpadJob = async (jobId: string): Promise<void> => {
  await launchpadFetch(`/api/launchpad/events/${encodeURIComponent(jobId)}/publish`, { method: 'POST' });
};

export const rejectLaunchpadJob = async (jobId: string): Promise<void> => {
  await launchpadFetch(`/api/launchpad/events/${encodeURIComponent(jobId)}/reject`, { method: 'POST' });
};

export const unpublishLaunchpadJob = async (jobId: string): Promise<void> => {
  await launchpadFetch(`/api/launchpad/events/${encodeURIComponent(jobId)}/unpublish`, { method: 'POST' });
};
