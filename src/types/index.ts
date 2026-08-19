export interface HeroMetric {
  id: string;
  label: string;
  productName: string;
  effectSize: string;
  ci: string;
  pValue: number;
  sparkline?: number[];
  unit?: string;
  halfLife?: string;
}

/** A single row of a product signal time series, as shaped by
 * GET /api/signals/{product}/{signal} and consumed by SignalExplorer. */
export interface SignalDataPoint {
  date: string;
  value: number;
  event: string | null;
}

export interface AnalysisSummary {
  method: string;
  status: 'significant' | 'not-significant' | 'pending';
  effectEstimate: string;
  ci: string;
  pValue: number;
}

/** A single related-document reference within a RelatedGroup — enough to
 * render a short link/snippet without a second fetch. */
export interface RelatedItem {
  excerpt: string;
  source: string;
  date: string | null;
}

/** One "reason" a set of other documents is related to a result (e.g. same
 * launch event, same signal source). `items` is capped server-side (3-4);
 * `total` carries the full count so the UI can render "+N more". */
export interface RelatedGroup {
  value: string;
  label: string;
  total: number;
  items: RelatedItem[];
}

export interface CorpusDocument {
  id: string;
  source: string;
  date: string;
  relevance: number;
  excerpt: string;
  /** Keyed by relation type, e.g. "same_launch_event" | "same_signal_source".
   * A key is present only when that group has at least one match. */
  related: Record<string, RelatedGroup>;
}

/** Corpus-wide counts per filter value, e.g. { launch_event: { "gpt-5": 9 }, ... } */
export type FacetCounts = Record<string, Record<string, number>>;

/** One entry of the `/search` endpoint's `results` array, as sent by
 * modal_corpus.py — see its `search()` handler. Field names here are
 * intentionally the raw snake_case wire shape (not yet mapped into a
 * CorpusDocument); `related` reuses RelatedGroup since its wire shape is
 * identical to the client-side one. */
export interface RawSearchResult {
  document: string;
  source: string;
  date: string | null;
  relevance_score: number;
  related: Record<string, RelatedGroup>;
}

/** Full response body of POST /search on the Modal corpus service. */
export interface SearchResponse {
  results: RawSearchResult[];
  summary: string | null;
  total_matches: number;
  facet_counts: FacetCounts;
}

/** Result shape of GET /api/results/did/{launch}, as written by did.py. */
export interface DidResult {
  method: string;
  treatment: string;
  control: string;
  launch_date: string;
  launch_week: string;
  n_pre: number;
  n_post: number;
  did_estimate: number;
  did_se: number;
  ci_95: [number, number];
  p_value: number;
  significant: boolean;
  parallel_trends: {
    coef: number;
    p_value: number;
    pass: boolean;
  };
  durable_lift: {
    pre_mean_gap: number;
    post_mean_gap: number;
    week12_gap: number;
    t_pval: number;
    durable: boolean;
  };
}

/** One row of `CausalImpactResult.monthly`. */
export interface CausalImpactMonthlyRow {
  month: string;
  actual: number;
  counterfactual: number;
  effect: number;
  predicted_delta: number;
  band_lo: number;
  band_hi: number;
}

/** One entry of `CausalImpactResult.placebo_tests`. */
export interface CausalImpactPlaceboTest {
  series: string;
  against: string;
  mean_effect: number;
  ci_95: [number, number];
  r2_pass: boolean;
  significant: boolean;
  pass: boolean;
}

/** Result shape of GET /api/results/causal-impact/{launch}, as written by causal_impact.py. */
export interface CausalImpactResult {
  method: string;
  treated_series: string;
  covariates: string[];
  launch_date: string;
  pre_start: string;
  n_pre_months: number;
  n_post_months: number;
  insufficient_post_period_data: boolean;
  first_diff_r2: number;
  last_pre_level: number;
  primary_model: string;
  covariates_significant: boolean;
  mean_effect: number;
  ci_95: [number, number];
  significant: boolean;
  month3_effect: number;
  durable: boolean;
  model_quality: {
    first_diff_r2: number;
    r2_pass: boolean;
    resid_std: number;
    covariates_f_pvalue: number;
    covariates_significant: boolean;
    covariate_adjusted: {
      mean_effect: number;
      ci_95: [number, number];
      significant: boolean;
      r2_pass: boolean;
    };
    caveat: string;
    donor_pool_caveat: string;
  };
  baseline_drift: {
    mean_effect: number;
    ci_95: [number, number];
    significant: boolean;
    note: string;
  };
  monthly: CausalImpactMonthlyRow[];
  placebo_tests: CausalImpactPlaceboTest[];
  placebo_pass: boolean;
}

/** One row of `SyntheticControlResult.weekly`. */
export interface SyntheticControlWeeklyRow {
  week: string;
  actual: number;
  synthetic: number;
  gap: number;
}

/** One entry of `SyntheticControlResult.variants` (alternate weighting schemes). */
export interface SyntheticControlVariant {
  weights: Record<string, number>;
  pre_mspe: number;
  pre_rmse: number;
  relative_mspe: number;
  mspe_pass: boolean;
  mean_post_gap: number;
  week12_gap: number;
  permutation_p: number;
  min_p: number;
  top_ranked: boolean;
  durable: boolean;
  verdict: 'durable' | 'suggestive' | 'not_supported';
  intercept?: number;
}

/** Result shape of GET /api/results/synthetic-control/{launch}, as written by synthetic_control.py. */
export interface SyntheticControlResult {
  method: string;
  treated: string;
  donors: string[];
  launch_date: string;
  launch_week: string;
  n_pre_weeks: number;
  n_post_weeks: number;
  weights: Record<string, number>;
  pre_mspe: number;
  pre_rmse: number;
  relative_mspe: number;
  mspe_pass: boolean;
  mean_post_gap: number;
  week12_gap: number;
  permutation_p: number;
  min_p: number;
  top_ranked: boolean;
  durable: boolean;
  verdict: 'durable' | 'suggestive' | 'not_supported';
  inference_note?: string;
  placebo_mean_gaps: Record<string, number>;
  weekly: SyntheticControlWeeklyRow[];
  variants: Record<string, SyntheticControlVariant>;
  primary_variant: string;
}

/** One entry of `EventsResponse.events`, as returned by GET /api/events.
 * `availability` is keyed by method slug ("did" | "causal-impact" |
 * "synthetic-control") -- true only when that method has both a configured
 * series AND a precomputed results file on disk for this event. */
export interface EventInfo {
  slug: string;
  name: string;
  date: string;
  availability: Record<string, boolean>;
}

/** Full response body of GET /api/events. */
export interface EventsResponse {
  n_events: number;
  events: EventInfo[];
}

/** One mapped result from POST /api/web-search — our own Vercel function's
 * response shape (already mapped from Tavily's wire format), NOT Tavily's
 * raw shape. These are live, un-curated web results: distinct from
 * RawSearchResult/CorpusDocument, which come from the tracked, dated corpus. */
export interface WebSearchResultItem {
  title: string;
  url: string;
  content: string;
  score: number;
  publishedDate: string | null;
}

/** Full response body of POST /api/web-search, on success. Errors instead
 * return `{ error: string }` with a non-2xx status — see src/lib/api.ts's
 * searchWeb for how that's surfaced. */
export interface WebSearchResponse {
  query: string;
  results: WebSearchResultItem[];
}

// ---------------------------------------------------------------------------
// Launchpad (Stage 3 admin console) — matches launchpad.py's JobStore job
// dict exactly (see JobStore.create_job for the authoritative shape) and
// api/launchpad_routes.py's request/response bodies. These are ADMIN-only
// endpoints, gated by the X-Launchpad-Key header — see src/lib/launchpadApi.ts.
// ---------------------------------------------------------------------------

/** `job.candidate` — the human-supplied onboarding input, plus the derived slug. */
export interface LaunchpadCandidate {
  slug: string;
  name: string | null;
  date: string | null;
  github_repo: string | null;
  trends_term: string | null;
  hn_term: string | null;
}

/** One entry of `job.log`, oldest first. */
export interface LaunchpadLogEntry {
  ts: string;
  step: string;
  level: 'info' | 'warning' | 'error';
  detail: string;
}

/** One entry of `job.sources.{github,trends,hn}`. */
export interface LaunchpadSourceStatus {
  supplied: string | null;
  probe_passed: boolean | null;
  reason: string | null;
  collected: boolean;
  collect_reason: string | null;
}

export type LaunchpadMethodKey = 'did' | 'causal-impact' | 'synthetic-control';

/** One entry of `job.per_method`. `result` reuses the same result shapes the
 * public results pages already consume (per-method key indicates which). */
export interface LaunchpadMethodStatus {
  available: boolean | null;
  reason: string | null;
  result: DidResult | CausalImpactResult | SyntheticControlResult | null;
}

/** One candidate row within `job.selection.{sc_donors,ci_covariates,did_control}.candidates`.
 * Fields are a union of what each pool actually populates:
 *  - sc_donors:     z_score, pre_mean, post_mean
 *  - ci_covariates: z_score only (always `included: true` server-side — Trends
 *                    co-normalization means every term's own launch registers
 *                    as a deviation, see donor_pool_caveat)
 *  - did_control:   parallel_trends_p, pass
 * `included` on this candidate object is the AUDIT's own informational flag,
 * not necessarily the operator's live selection — compare against
 * `selected`/`selected` array on the parent object for the actual pick. */
export interface LaunchpadSelectionCandidate {
  name: string;
  z_score?: number | null;
  pre_mean?: number | null;
  post_mean?: number | null;
  parallel_trends_p?: number | null;
  pass?: boolean | null;
  included: boolean;
  reason?: string | null;
}

/** `job.selection` — the full audited candidate pool per method, plus the
 * auto-selected (or override-applied) picks actually used for precompute. */
export interface LaunchpadSelection {
  sc_donors: { selected: string[]; candidates: LaunchpadSelectionCandidate[] };
  ci_covariates: { selected: string[]; candidates: LaunchpadSelectionCandidate[] };
  did_control: { selected: string | null; candidates: LaunchpadSelectionCandidate[] };
}

export type LaunchpadJobStatus =
  | 'queued' | 'probing' | 'collecting_github' | 'collecting_trends' | 'collecting_hn'
  | 'auditing' | 'selecting' | 'precomputing' | 'awaiting_review'
  | 'publishing' | 'published' | 'rejected' | 'unpublished' | 'failed';

/** Full job dict, as returned by every /api/launchpad/events* route (see
 * launchpad.py's JobStore.create_job for the authoritative shape). */
export interface LaunchpadJob {
  job_id: string;
  status: LaunchpadJobStatus;
  auto_publish: boolean;
  created_at: string;
  candidate: LaunchpadCandidate;
  log: LaunchpadLogEntry[];
  sources: {
    github: LaunchpadSourceStatus;
    trends: LaunchpadSourceStatus;
    hn: LaunchpadSourceStatus;
  };
  per_method: Record<LaunchpadMethodKey, LaunchpadMethodStatus>;
  selection: LaunchpadSelection;
  staging_dir: { data: string | null; plots: string | null };
  registry_written: boolean;
  /** Only present once a job has hit an unrecoverable error (probing's early
   * validation failure, or run_pipeline()'s catch-all). */
  failure?: { step: string; error: string } | null;
}

/** Body of POST /api/launchpad/events/{job_id}/override — matches events.json's
 * own `overrides` block. Any subset of the three keys may be present. */
export interface LaunchpadOverrides {
  synthetic_control?: { donors: string[] };
  causal_impact?: { covariates: string[] };
  did?: { control: string };
}
