import { FacetCounts } from '@/types';
import { LAUNCH_EVENTS, SIGNAL_SOURCES } from '@/components/corpus/FilterSidebar';

interface Props {
  /** Best-effort 1-sentence LLM summary of the current result set. Null
   * whenever the free-tier daily LLM quota is exhausted or the call
   * otherwise fails — that's expected, not an error, so it degrades to a
   * plain "unavailable" line rather than anything alarming. */
  summary?: string | null;
  /** Corpus-wide counts from the last search response, used to render the
   * taxonomy legend's counts. Undefined before the first search. */
  facetCounts?: FacetCounts;
}

/**
 * Corpus Overview panel — replaces the old click-to-traverse entity graph
 * side panel (removed: related documents now render inline per-result in
 * ResultCard, since /search returns them directly with no round-trip
 * needed). Repurposed for two low-effort, honest things instead of a
 * now-dead panel: the search's LLM summary line, and a static reference
 * legend for the corpus's taxonomy.
 */
const CorpusOverviewPanel = ({ summary, facetCounts }: Props) => {
  return (
    <div className="w-[320px] bg-surface h-full sticky top-14 border-l border-border flex flex-col overflow-y-auto">
      <div className="p-6 border-b border-border">
        <h3 className="text-card-label mb-3">AI Summary</h3>
        {summary ? (
          <p className="text-[12px] text-foreground font-sans leading-relaxed">{summary}</p>
        ) : (
          <p className="text-[12px] text-muted-foreground font-sans leading-relaxed">
            Run a search to see a short AI-generated summary of the matched documents.
            Unavailable when the free-tier daily LLM quota is exhausted — search results
            are unaffected either way.
          </p>
        )}
      </div>

      <div className="p-6 flex-1">
        <h3 className="text-card-label mb-4">Corpus Overview</h3>
        <p className="text-[12px] text-muted-foreground font-sans leading-relaxed mb-6">
          14 documents · 22 chunks, spanning three launch events and four signal sources.
        </p>

        <div className="space-y-5">
          <div>
            <span className="text-[10px] uppercase font-mono text-muted-foreground tracking-widest block mb-2">
              Launch Events
            </span>
            <div className="space-y-1.5">
              {LAUNCH_EVENTS.map((v) => {
                const count = facetCounts?.launch_event?.[v.value];
                return (
                  <div key={v.value} className="flex justify-between items-center text-[12px] font-sans">
                    <span className={count === 0 ? 'text-muted-foreground' : 'text-foreground'}>{v.label}</span>
                    {count !== undefined && (
                      <span className="text-[10px] font-mono text-muted-2">{count}</span>
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          <div>
            <span className="text-[10px] uppercase font-mono text-muted-foreground tracking-widest block mb-2">
              Signal Sources
            </span>
            <div className="space-y-1.5">
              {SIGNAL_SOURCES.map((v) => {
                const count = facetCounts?.signal_source?.[v.value];
                return (
                  <div key={v.value} className="flex justify-between items-center text-[12px] font-sans">
                    <span className={count === 0 ? 'text-muted-foreground' : 'text-foreground'}>{v.label}</span>
                    {count !== undefined && (
                      <span className="text-[10px] font-mono text-muted-2">{count}</span>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        <p className="text-[11px] text-muted-foreground font-sans leading-relaxed mt-8 pt-6 border-t border-border">
          Related documents for each result — sharing the same launch event and/or signal
          source — render inline under its excerpt, not here.
        </p>
      </div>
    </div>
  );
};

export default CorpusOverviewPanel;
