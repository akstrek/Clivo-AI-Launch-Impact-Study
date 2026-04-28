import { GraphEntity } from '@/types';

interface ConnectedEntity {
  entity: string;
  relationship: string;
  entity_type: string;
  weight: number;
}

interface EntityData {
  entity_id: string;
  found: boolean;
  entity_type: string;
  description: string;
  connected_entities: ConnectedEntity[];
  degree: number;
}

interface Props {
  graphSummary?: string | null;
  entityData?: EntityData | null;
  entityLoading?: boolean;
}

const STATIC_ENTITIES: GraphEntity[] = [
  { id: '1', name: 'OpenAI Pricing', type: 'pricing-event' },
  { id: '2', name: 'Reddit (r/LocalLLaMA)', type: 'community' },
  { id: '3', name: 'Crawl4AI', type: 'data-pipeline' },
  { id: '4', name: 'GitHub Stars', type: 'signal' },
  { id: '5', name: 'Claude Opus', type: 'product' },
];

const GraphSummaryPanel = ({ graphSummary, entityData, entityLoading }: Props) => {
  const hasEntityData = entityData?.found;
  const connectedEntities = entityData?.connected_entities ?? [];

  return (
    <div className="w-[320px] bg-surface h-full sticky top-14 border-l border-border flex flex-col">
      <div className="p-6 border-b border-border">
        <h3 className="text-card-label mb-3">Graph Summary</h3>
        {graphSummary ? (
          <p className="text-[12px] text-foreground font-sans leading-relaxed">{graphSummary}</p>
        ) : (
          <p className="text-[12px] text-foreground font-sans leading-relaxed">
            Graph traversal identified clusters around{' '}
            <span className="text-accent underline decoration-accent/30 decoration-2">pricing reactions</span>{' '}
            in technical subreddits, strongly linked to subsequent GitHub migration signals.
          </p>
        )}
      </div>

      <div className="flex-1 p-6 overflow-y-auto">
        <h3 className="text-card-label mb-4">
          {hasEntityData ? `Connections for "${entityData!.entity_id}"` : 'Top Connected Entities'}
        </h3>

        {entityLoading && (
          <div className="text-[11px] font-mono text-muted tracking-widest">LOADING…</div>
        )}

        {!entityLoading && hasEntityData && connectedEntities.length > 0 && (
          <div className="space-y-4">
            {connectedEntities.slice(0, 5).map((c) => (
              <div key={c.entity} className="flex flex-col gap-1 border-l-2 border-border-strong pl-3 group cursor-pointer hover:border-accent transition-colors">
                <span className="text-[13px] font-medium text-foreground group-hover:text-accent transition-colors">
                  {c.entity}
                </span>
                <span className="text-[10px] uppercase font-mono text-muted-2 tracking-tighter">
                  TYPE: {c.entity_type || 'entity'} &nbsp;|&nbsp; WT: {c.weight.toFixed(2)}
                </span>
              </div>
            ))}
          </div>
        )}

        {!entityLoading && !hasEntityData && (
          <div className="space-y-4">
            {STATIC_ENTITIES.map((entity) => (
              <div key={entity.id} className="flex flex-col gap-1 border-l-2 border-border-strong pl-3 group cursor-pointer hover:border-accent transition-colors">
                <span className="text-[13px] font-medium text-foreground group-hover:text-accent transition-colors">
                  {entity.name}
                </span>
                <span className="text-[10px] uppercase font-mono text-muted-2 tracking-tighter">
                  TYPE: {entity.type}
                </span>
              </div>
            ))}
          </div>
        )}

        <div className="mt-12 bg-surface-2 p-4 border border-border">
          <span className="text-card-label text-muted text-[10px] block mb-2">GRAPH TRAVERSAL STATS</span>
          <div className="grid grid-cols-2 gap-4">
            <div className="flex flex-col">
              <span className="text-[16px] font-bold font-mono text-foreground">
                {hasEntityData ? entityData!.degree : '12.4k'}
              </span>
              <span className="text-[9px] uppercase text-muted font-mono">
                {hasEntityData ? 'Connections' : 'Nodes'}
              </span>
            </div>
            <div className="flex flex-col">
              <span className="text-[16px] font-bold font-mono text-foreground">
                {hasEntityData ? (entityData!.entity_type || '—') : '48.2k'}
              </span>
              <span className="text-[9px] uppercase text-muted font-mono">
                {hasEntityData ? 'Entity Type' : 'Edges'}
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default GraphSummaryPanel;
