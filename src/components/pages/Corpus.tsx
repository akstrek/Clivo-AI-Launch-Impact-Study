import { useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import FilterSidebar, { CorpusFilters, LAUNCH_EVENTS } from '@/components/corpus/FilterSidebar';
import CorpusSearch from '@/components/corpus/CorpusSearch';
import CorpusResultCard from '@/components/corpus/CorpusResultCard';
import WebResultCard from '@/components/corpus/WebResultCard';
import CorpusOverviewPanel from '@/components/corpus/CorpusOverviewPanel';
import { Button } from '@/components/ui/button';
import { CorpusDocument, FacetCounts, RawSearchResult, SearchResponse, WebSearchResultItem } from '@/types';
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion';
import { searchCorpus, searchWeb } from '@/lib/api';

const DEFAULT_FILTERS: CorpusFilters = {
  launch_event: null,
  signal_source: null,
  time_window: null,
  sentiment: null,
};

function mapApiResult(r: RawSearchResult, i: number): CorpusDocument {
  return {
    id: String(i),
    source: (r.source ?? 'CORPUS').toUpperCase(),
    date: r.date ?? 'N/A',
    relevance: r.relevance_score ?? 0,
    excerpt: (r.document ?? '').slice(0, 600),
    related: r.related ?? {},
  };
}

/** Tiered, honest loading copy staged by elapsed time (no server progress
 * signal exists for this serverless corpus service, so faking the stage off
 * a client timer is the right call): a plain status-line update, not a
 * spinner/skeleton — matches the page's terminal aesthetic. */
function loadingMessage(elapsedMs: number): string {
  const s = Math.floor(elapsedMs / 1000);
  if (s < 3) return 'SEARCHING…';
  if (s < 10) return `SEARCHING… (${s}s)`;
  return `COLD START — SERVERLESS INDEX WAKING UP, CAN TAKE UP TO ~60S (${s}s)`;
}

export default function Corpus() {
  const [query, setQuery] = useState('');
  const [filters, setFilters] = useState<CorpusFilters>(DEFAULT_FILTERS);
  const [results, setResults] = useState<CorpusDocument[]>([]);
  const [summary, setSummary] = useState<string | null>(null);
  const [facetCounts, setFacetCounts] = useState<FacetCounts | undefined>(undefined);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState<string>();
  const [hasSearched, setHasSearched] = useState(false);
  const [elapsedMs, setElapsedMs] = useState(0);
  const [lastQuery, setLastQuery] = useState('');

  // Live web search (Tavily via api/web-search.ts) — fired in parallel with
  // searchCorpus above, not chained after it, so fast results appear on
  // screen without waiting on the corpus service's cold-start latency.
  // Kept entirely separate from the corpus's own `searching`/`results`
  // state: these are live, un-curated results, not tracked-corpus documents.
  const [webResults, setWebResults] = useState<WebSearchResultItem[]>([]);
  const [webSearching, setWebSearching] = useState(false);
  const [webError, setWebError] = useState<string>();

  const timerRef = useRef<number | null>(null);
  const [searchParams, setSearchParams] = useSearchParams();

  useEffect(() => () => {
    if (timerRef.current) window.clearInterval(timerRef.current);
  }, []);

  const runSearch = (overrideFilters?: CorpusFilters, overrideQuery?: string) => {
    const q = (overrideQuery ?? query).trim();
    if (!q) return;
    const f = overrideFilters ?? filters;

    setSearching(true);
    setHasSearched(true);
    setSearchError(undefined);
    setLastQuery(q);
    setElapsedMs(0);

    const start = Date.now();
    if (timerRef.current) window.clearInterval(timerRef.current);
    timerRef.current = window.setInterval(() => setElapsedMs(Date.now() - start), 250);

    // Previous results (if any) stay mounted and dimmed via `searching` below
    // — stale-while-revalidate, not a blank flash — until this settles.
    searchCorpus(q, f)
      .then((data: SearchResponse) => {
        setResults((data.results ?? []).map(mapApiResult));
        setSummary(data.summary ?? null);
        setFacetCounts(data.facet_counts ?? facetCounts);
      })
      .catch((e) => {
        setResults([]);
        setSummary(null);
        setSearchError(String(e?.message ?? e));
      })
      .finally(() => {
        setSearching(false);
        if (timerRef.current) {
          window.clearInterval(timerRef.current);
          timerRef.current = null;
        }
      });

    // Fired independently (not Promise.all'd with searchCorpus above) so
    // whichever resolves first updates the UI first — the entire point of
    // adding this is that it's fast where the corpus search is slow.
    setWebSearching(true);
    setWebError(undefined);
    const launchLabel = f.launch_event
      ? LAUNCH_EVENTS.find((e) => e.value === f.launch_event)?.label ?? null
      : null;
    searchWeb(q, launchLabel)
      .then((data) => {
        setWebResults(data.results ?? []);
      })
      .catch((e) => {
        setWebResults([]);
        setWebError(String(e?.message ?? e));
      })
      .finally(() => {
        setWebSearching(false);
      });
  };

  // Supports the navbar SearchBar linking here as `/corpus?q=...` — run the
  // query once on mount, then drop it from the URL so it doesn't re-fire on
  // a later filter-triggered re-render.
  useEffect(() => {
    const initialQuery = searchParams.get('q');
    if (initialQuery) {
      setQuery(initialQuery);
      runSearch(undefined, initialQuery);
      setSearchParams({}, { replace: true });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const clearFiltersAndRetry = () => {
    setFilters(DEFAULT_FILTERS);
    runSearch(DEFAULT_FILTERS);
  };

  const isFilterActive = Object.values(filters).some((v) => v !== null);
  const isZeroResults = hasSearched && !searching && !searchError && results.length === 0;

  return (
    <div className="flex h-[calc(100vh-56px)] overflow-hidden">
      <FilterSidebar filters={filters} onFiltersChange={setFilters} onApply={() => runSearch()} facetCounts={facetCounts} />

      <div className="flex-1 flex flex-col overflow-y-auto">
        <CorpusSearch value={query} onChange={setQuery} onSearch={() => runSearch()} />

        <div className="p-6 bg-background space-y-6">
          <div className="flex justify-between items-center text-card-label text-muted-foreground px-1">
            <span className={searchError ? 'text-critical' : undefined}>
              {searching
                ? loadingMessage(elapsedMs)
                : searchError
                ? `SEARCH FAILED — ${searchError}`
                : hasSearched
                ? `${results.length} DOCUMENTS MATCHED`
                : 'ENTER A QUERY ABOVE TO SEARCH THE CORPUS'}
            </span>
          </div>

          {searchError && (
            <div role="alert" className="border border-critical/30 bg-critical/5 p-4">
              <p className="text-[11px] font-mono font-bold tracking-widest text-critical">DATA UNAVAILABLE</p>
              <p className="text-xs font-mono text-muted-foreground mt-1">{searchError}</p>
            </div>
          )}

          {hasSearched && (
            <div className="border border-accent/30 bg-accent/5 p-4 flex flex-col gap-3">
              <div className="flex justify-between items-center flex-wrap gap-2">
                <span className="text-[11px] font-mono font-bold tracking-widest text-accent">
                  LIVE WEB RESULTS{!webSearching && !webError ? ` (${webResults.length})` : ''}
                </span>
                <span className="text-[10px] font-mono text-muted-foreground uppercase tracking-wide text-right">
                  Live &amp; un-curated — not part of the corpus or the causal analysis
                </span>
              </div>

              {filters.time_window && (
                <p className="text-[10px] font-mono text-muted-foreground">
                  Note: the time window filter applies to corpus results only — generic web content has no
                  weeks-relative-to-launch structure to filter on.
                </p>
              )}

              {webSearching && (
                <p className="text-xs font-mono text-muted-foreground">SEARCHING LIVE WEB…</p>
              )}

              {webError && !webSearching && (
                <p className="text-xs font-mono text-critical">{webError}</p>
              )}

              {!webSearching && !webError && webResults.length === 0 && (
                <p className="text-xs font-mono text-muted-foreground">No live web results for this query.</p>
              )}

              {webResults.length > 0 && (
                <div className="grid grid-cols-1 gap-3">
                  {webResults.map((r, i) => (
                    <WebResultCard key={`${r.url}-${i}`} result={r} />
                  ))}
                </div>
              )}
            </div>
          )}

          {isZeroResults && (
            <div className="border border-border-strong bg-surface-2 p-4 flex flex-col gap-3">
              <p className="text-[11px] font-mono font-bold tracking-widest text-foreground">NO DOCUMENTS MATCHED</p>
              <p className="text-xs font-mono text-muted-foreground">
                Searched "{lastQuery}"{isFilterActive ? ' with active filters' : ''} — 0 of 22 chunks in the corpus matched.
              </p>
              {isFilterActive && (
                <Button
                  onClick={clearFiltersAndRetry}
                  className="self-start bg-accent hover:bg-accent/90 text-background font-bold text-[11px] uppercase tracking-wider rounded-none h-8 px-4"
                >
                  Clear Filters &amp; Retry
                </Button>
              )}
            </div>
          )}

          <div
            className={`grid grid-cols-1 gap-4 transition-opacity duration-150 ${searching ? 'opacity-40 pointer-events-none' : 'opacity-100'}`}
          >
            {results.map((doc) => (
              <CorpusResultCard key={doc.id} doc={doc} query={query} />
            ))}
          </div>

          <div className="mt-12 pt-8 border-t border-border">
            <Accordion className="w-full">
              <AccordionItem value="methodology" className="border-border">
                <AccordionTrigger className="text-card-label text-muted-foreground hover:text-accent transition-colors py-2 uppercase tracking-widest no-underline">
                  Methodology & Data Provenance
                </AccordionTrigger>
                <AccordionContent className="bg-surface p-6 mt-2 border border-border">
                  <div className="max-w-3xl space-y-4">
                    <p className="text-[13px] leading-relaxed text-foreground">
                      This explorer queries the complete public signal corpus underlying
                      Clivo's analysis — GitHub stars, Google Trends, and HN threads. The
                      corpus's own "Web Coverage" source tag exists in the filter taxonomy
                      but is currently empty (0 of 22 chunks) — no web-crawled documents
                      have been ingested into the tracked corpus yet. Reddit data added
                      once API access approved.
                    </p>
                    <p className="text-[13px] leading-relaxed text-foreground">
                      Live web coverage is available separately, above, via a real-time
                      search fired alongside every query. Those results are un-curated,
                      not dated or provenance-tracked like the corpus, and are not part of
                      the underlying causal analysis — treat them as a fast supplementary
                      signal, not corpus data.
                    </p>
                    <p className="text-[13px] leading-relaxed text-foreground">
                      Each result surfaces related documents elsewhere in the corpus that
                      share its launch event or signal source — a deterministic tag match
                      against already-known metadata, not an LLM-inferred relationship.
                    </p>
                    <div className="grid grid-cols-2 gap-8 pt-4 border-t border-border mt-4">
                      <div className="flex flex-col gap-2">
                        <span className="text-[10px] uppercase font-bold text-accent">Best for:</span>
                        <p className="text-[12px] text-muted-foreground font-sans">
                          How communities reacted to specific launches, language
                          patterns around durable vs transient adoption, narrative arcs.
                        </p>
                      </div>
                      <div className="flex flex-col gap-2">
                        <span className="text-[10px] uppercase font-bold text-critical">Not optimal for:</span>
                        <p className="text-[12px] text-muted-foreground font-sans">
                          Precise numerical estimates (use causal analysis
                          pages), events outside the 2023–2025 corpus window.
                        </p>
                      </div>
                    </div>
                  </div>
                </AccordionContent>
              </AccordionItem>
            </Accordion>
          </div>
        </div>
      </div>

      <CorpusOverviewPanel summary={summary} facetCounts={facetCounts} />
    </div>
  );
}
