import React from 'react';
import { CorpusDocument } from '@/types';

interface ResultCardProps {
  doc: CorpusDocument;
}

const ResultCard: React.FC<ResultCardProps> = ({ doc }) => {
  const highlightTerms = (text: string) => {
    // Mock highlight for demonstration
    const terms = ['GPT-5', 'pricing', 'modal', 'causal'];
    let highlighted = text;
    terms.forEach(term => {
      const regex = new RegExp(term, 'gi');
      highlighted = highlighted.replace(regex, `<mark class="bg-accent text-background px-0.5 rounded-sm font-medium">${term}</mark>`);
    });
    return <div dangerouslySetInnerHTML={{ __html: highlighted }} />;
  };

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

      <div className="text-[13px] leading-relaxed text-foreground font-sans">
        {highlightTerms(doc.excerpt)}
      </div>

      <div className="flex flex-wrap gap-2 mt-2">
        <span className="text-[10px] font-mono text-muted uppercase self-center mr-1">Connections:</span>
        {doc.connectedEntities.map((entity) => (
          <button 
            key={entity} 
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
