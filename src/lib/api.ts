/**
 * Clivo API Client — wired to FastAPI backend + Modal corpus endpoints.
 */

const API_URL = (import.meta as any).env?.VITE_API_URL ?? 'http://localhost:8000';
const MODAL_SEARCH_URL = (import.meta as any).env?.VITE_MODAL_SEARCH_URL ?? '';
const MODAL_ENTITIES_URL = (import.meta as any).env?.VITE_MODAL_ENTITIES_URL ?? '';

const ok = (r: Response) => { if (!r.ok) throw new Error(`${r.status} ${r.statusText}`); return r; };

export const fetchDidResults = () =>
  fetch(`${API_URL}/api/results/did`).then(ok).then(r => r.json());

export const fetchCausalImpactResults = () =>
  fetch(`${API_URL}/api/results/causal-impact`).then(ok).then(r => r.json());

export const fetchSyntheticControlResults = () =>
  fetch(`${API_URL}/api/results/synthetic-control`).then(ok).then(r => r.json());

export const fetchSignal = (product: string, signal: string) =>
  fetch(`${API_URL}/api/signals/${product}/${signal}`).then(ok).then(r => r.json());

export const fetchSummary = () =>
  fetch(`${API_URL}/api/summary`).then(ok).then(r => r.json());

export const searchCorpus = (query: string, filters: Record<string, string | null>) =>
  fetch(MODAL_SEARCH_URL, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ query, filters }),
  }).then(ok).then(r => r.json());

export const traverseEntity = (entityId: string) =>
  fetch(MODAL_ENTITIES_URL, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ entity_id: entityId }),
  }).then(ok).then(r => r.json());
