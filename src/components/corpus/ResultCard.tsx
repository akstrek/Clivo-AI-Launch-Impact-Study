import React from 'react';
import { CorpusDocument } from '@/types';

interface ResultCardProps {
  doc: CorpusDocument;
  query?: string;
  onEntityClick?: (entity: string) => void;
}

function highlight(text: string, query: string): string {
  if (!query.trim()) return text;
  const terms = query.trim().split(/\s+/).filter(t => t.length > 2);
  let out = text;
  terms.forEach(term => {
    const re = new RegExp(term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi');
    out = out.replace(re, m => `<mark class="bg-accent text-background px-0.5 rounded-sm font-medium">${m}</mark>`);
  });
  return out;
}

const ResultCard: React.FC<ResultCardProps> = ({ doc, query = '', onEntityClick }) => {
  return (
    <div className="bg-surface border border-border p-5 flex flex-col gap-4 group hover:border-border-strong transition-colors">
      <div className="flex justify-between items-center bg-surface">
        <div className="flex items-center gap-3">
          <span className="bg-surface-2 px-2 py-0.5 text-[10px] font-mono text-foreground uppercase border border-border">
            {doc.source}
          </span>
          <span className="text-[11px] font-mono text-muted">{doc.date}</span>
        </div>
        <div className="text-[11px] font-mono text-accent">
          SCORE: {doc.relevance.toFixed(2)}
        </div>
      </div>

      <div
        className="text-[13px] leading-relaxed text-foreground font-sans"
        dangerouslySetInnerHTML={{ __html: highlight(doc.excerpt, query) }}
      />

      <div className="flex flex-wrap gap-2 mt-2">
        <span className="text-[10px] font-mono text-muted uppercase self-center mr-1">Connections:</span>
        {doc.connectedEntities.map((entity) => (
          <button
            key={entity}
            onClick={() => onEntityClick?.(entity)}
            className="px-2 py-0.5 bg-surface-2 border border-border text-[10px] font-mono text-muted-foreground hover:text-accent hover:border-accent transition-all"
          >
            {entity}
          </button>
        ))}
      </div>
    </div>
  );
};

export default ResultCard;
