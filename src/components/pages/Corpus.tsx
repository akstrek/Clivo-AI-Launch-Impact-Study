import { useState } from 'react';
import FilterSidebar, { CorpusFilters } from '@/components/corpus/FilterSidebar';
import CorpusSearch from '@/components/corpus/CorpusSearch';
import ResultCard from '@/components/corpus/ResultCard';
import GraphSummaryPanel from '@/components/corpus/GraphSummaryPanel';
import { CorpusDocument } from '@/types';
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion';
import { searchCorpus, traverseEntity } from '@/lib/api';

const DEFAULT_FILTERS: CorpusFilters = {
  launch_event: null,
  signal_source: null,
  time_window: null,
  sentiment: null,
};

function mapApiResult(r: any, i: number): CorpusDocument {
  return {
    id: String(i),
    source: (r.source ?? 'CORPUS').toUpperCase(),
    date: r.date ?? 'N/A',
    relevance: r.relevance_score ?? 0,
    excerpt: (r.document ?? '').slice(0, 600),
    connectedEntities: (r.graph_neighbors ?? []).map((n: any) => n.entity).filter(Boolean),
  };
}

export default function Corpus() {
  const [query, setQuery] = useState('');
  const [filters, setFilters] = useState<CorpusFilters>(DEFAULT_FILTERS);
  const [results, setResults] = useState<CorpusDocument[]>([]);
  const [graphSummary, setGraphSummary] = useState<string | null>(null);
  const [searching, setSearching] = useState(false);
  const [entityData, setEntityData] = useState<any>(null);
  const [entityLoading, setEntityLoading] = useState(false);
  const [hasSearched, setHasSearched] = useState(false);

  const runSearch = () => {
    if (!query.trim()) return;
    setSearching(true);
    setHasSearched(true);
    searchCorpus(query, filters)
      .then((data: any) => {
        setResults((data.results ?? []).map(mapApiResult));
        setGraphSummary(data.graph_summary ?? null);
      })
      .catch(console.error)
      .finally(() => setSearching(false));
  };

  const handleEntityClick = (entityId: string) => {
    setEntityLoading(true);
    setEntityData(null);
    traverseEntity(entityId)
      .then(setEntityData)
      .catch(console.error)
      .finally(() => setEntityLoading(false));
  };

  const displayDocs = hasSearched ? results : [];

  return (
    <div className="flex h-[calc(100vh-56px)] overflow-hidden">
      <FilterSidebar filters={filters} onFiltersChange={setFilters} onApply={runSearch} />

      <div className="flex-1 flex flex-col overflow-y-auto">
        <CorpusSearch value={query} onChange={setQuery} onSearch={runSearch} />

        <div className="p-6 bg-background space-y-6">
          <div className="flex justify-between items-center text-card-label text-muted px-1">
            <span>
              {searching
                ? 'SEARCHING…'
                : hasSearched
                ? `${results.length} DOCUMENTS MATCHED`
                : 'ENTER A QUERY ABOVE TO SEARCH THE CORPUS'}
            </span>
            <span>
              {entityData?.found ? `ENTITY: ${entityData.entity_id} — ${entityData.degree} CONNECTIONS` : 'GRAPH TRAVERSED 1,242 ENTITIES'}
            </span>
          </div>

          <div className="grid grid-cols-1 gap-4">
            {displayDocs.map((doc) => (
              <ResultCard
                key={doc.id}
                doc={doc}
                query={query}
                onEntityClick={handleEntityClick}
              />
            ))}
          </div>

          <div className="mt-12 pt-8 border-t border-border">
            <Accordion type="single" collapsible className="w-full">
              <AccordionItem value="methodology" className="border-border">
                <AccordionTrigger className="text-card-label text-muted hover:text-accent transition-colors py-2 uppercase tracking-widest no-underline">
                  Methodology & Data Provenance
                </AccordionTrigger>
                <AccordionContent className="bg-surface p-6 mt-2 border border-border">
                  <div className="max-w-3xl space-y-4">
                    <p className="text-[13px] leading-relaxed text-foreground">
                      This explorer queries the complete public signal corpus underlying
                      Clivo's analysis — GitHub stars, Google Trends, HN threads, and web
                      coverage from openai.com, anthropic.com, and tech publications via
                      Crawl4AI and Common Crawl. Reddit data added once API access approved.
                    </p>
                    <p className="text-[13px] leading-relaxed text-foreground">
                      The graph layer captures entity relationships between products,
                      pricing events, sentiment shifts, and launch timing — surfacing
                      connections that pure vector search would miss.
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

      <GraphSummaryPanel
        graphSummary={graphSummary}
        entityData={entityData}
        entityLoading={entityLoading}
      />
    </div>
  );
}
