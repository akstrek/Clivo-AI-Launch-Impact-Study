import FilterSidebar from '@/components/corpus/FilterSidebar';
import CorpusSearch from '@/components/corpus/CorpusSearch';
import ResultCard from '@/components/corpus/ResultCard';
import GraphSummaryPanel from '@/components/corpus/GraphSummaryPanel';
import { CorpusDocument } from '@/types';
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion';

const mockDocs: CorpusDocument[] = [
  {
    id: '1',
    source: 'HACKER NEWS',
    date: '2025-08-14',
    relevance: 0.98,
    excerpt: 'The GPT-5 pricing modal suggests a shift towards token-based caching. Initial developer reaction is mixed, but causal analysis shows a 12% lift in GitHub stars for open-weight alternatives during the launch week.',
    connectedEntities: ['GPT-5', 'Pricing', 'Open-Weight']
  },
  {
    id: '2',
    source: 'TECHCRUNCH',
    date: '2025-08-15',
    relevance: 0.85,
    excerpt: 'Claude 4.0 release highlights the importance of causality in model evaluation. Anthropic signals a new era of robust research infrastructure.',
    connectedEntities: ['Claude 4.0', 'Causality', 'Evaluation']
  },
  {
    id: '3',
    source: 'OPENAI BLOG',
    date: '2025-08-12',
    relevance: 0.72,
    excerpt: 'Introducing GPT-5: A new frontier in research models. Our internal baseline shows significant improvement in multi-step reasoning tasks.',
    connectedEntities: ['GPT-5', 'Reasoning', 'Baseline']
  },
];

export default function Corpus() {
  return (
    <div className="flex h-[calc(100vh-56px)] overflow-hidden">
      <FilterSidebar />
      
      <div className="flex-1 flex flex-col overflow-y-auto">
        <CorpusSearch />
        
        <div className="p-6 bg-background space-y-6">
          <div className="flex justify-between items-center text-card-label text-muted px-1">
            <span>{mockDocs.length} DOCUMENTS MATCHED</span>
            <span>GRAPH TRAVERSED 1,242 ENTITIES</span>
          </div>

          <div className="grid grid-cols-1 gap-4">
            {mockDocs.map((doc) => (
              <ResultCard key={doc.id} doc={doc} />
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

      <GraphSummaryPanel />
    </div>
  );
}
