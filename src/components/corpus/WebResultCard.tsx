import React from 'react';
import { ExternalLink } from 'lucide-react';
import { WebSearchResultItem } from '@/types';

interface Props {
  result: WebSearchResultItem;
}

/**
 * Card for a single LIVE web result (Tavily, via api/web-search.ts) — kept
 * distinct from CorpusResultCard rather than reused: web results carry an
 * outbound `url` (corpus docs don't link anywhere), have no `related` groups,
 * and are deliberately NOT styled identically to corpus cards so it stays
 * visually obvious these are live/un-curated, not tracked-corpus documents.
 * Typed as React.FC (matching CorpusResultCard's convention) rather than a
 * bare arrow function — this project's JSX prop-checking otherwise flags
 * list-rendered components' `key` prop as an unknown excess property.
 */
const WebResultCard: React.FC<Props> = ({ result }) => {
  let hostname = result.url;
  try {
    hostname = new URL(result.url).hostname.replace(/^www\./, '');
  } catch {
    // leave hostname as the raw url string if it isn't parseable
  }

  return (
    <a
      href={result.url}
      target="_blank"
      rel="noopener noreferrer"
      className="bg-surface border border-border p-4 flex flex-col gap-2 hover:border-accent transition-colors group"
    >
      <div className="flex justify-between items-center gap-3">
        <span className="inline-flex items-center gap-1 text-[11px] font-mono text-accent truncate">
          {hostname}
          <ExternalLink size={11} className="shrink-0 opacity-60 group-hover:opacity-100" />
        </span>
        {result.publishedDate && (
          <span className="text-[10px] font-mono text-muted-foreground shrink-0">{result.publishedDate}</span>
        )}
      </div>
      <p className="text-[13px] font-sans font-medium text-foreground leading-snug">{result.title || result.url}</p>
      {result.content && (
        <p className="text-[12px] font-sans text-muted-foreground leading-relaxed line-clamp-3">{result.content}</p>
      )}
    </a>
  );
};

export default WebResultCard;
