/**
 * Clivo API Client - Placeholders for FastAPI + Modal integration
 */

const API_URL = (import.meta as any).env?.VITE_API_URL || '';
const MODAL_SEARCH_URL = (import.meta as any).env?.VITE_MODAL_SEARCH_URL || '';
const MODAL_ENTITIES_URL = (import.meta as any).env?.VITE_MODAL_ENTITIES_URL || '';

export const fetchDidResults = async () => {
  // return fetch(`${API_URL}/api/results/did`).then(r => r.json());
  console.log('Fetching DiD results from', API_URL);
  return null;
};

export const fetchCausalImpactResults = async () => {
  // return fetch(`${API_URL}/api/results/causal-impact`).then(r => r.json());
  return null;
};

export const fetchSyntheticControlResults = async () => {
  // return fetch(`${API_URL}/api/results/synthetic-control`).then(r => r.json());
  return null;
};

export const fetchSignal = async (product: string, signal: string) => {
  // return fetch(`${API_URL}/api/signals/${product}/${signal}`).then(r => r.json());
  return null;
};

export const fetchSummary = async () => {
  // return fetch(`${API_URL}/api/summary`).then(r => r.json());
  return null;
};

export const searchCorpus = async (query: string, filters: any) => {
  // return fetch(MODAL_SEARCH_URL, { method: 'POST', body: JSON.stringify({ query, filters }) }).then(r => r.json());
  console.log('Searching corpus via Modal LightRAG:', query);
  return null;
};

export const traverseEntity = async (entityId: string) => {
  // return fetch(`${MODAL_ENTITIES_URL}/${entityId}`).then(r => r.json());
  return null;
};
