import React, { useState } from 'react';
import { ChevronDown, ChevronRight } from 'lucide-react';
import { CorpusDocument, RelatedGroup } from '@/types';

interface ResultCardProps {
  doc: CorpusDocument;
  query?: string;
}

function escapeHtml(s: string): string {
  return s
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

/** Escapes the source text FIRST, then wraps matches in <mark>. Reversing this order
 * (highlighting raw text, then escaping) would re-open the excerpt to injected HTML,
 * since the excerpt itself comes from the corpus API, not just the user's own query. */
function highlight(text: string, query: string): string {
  const escaped = escapeHtml(text);
  if (!query.trim()) return escaped;
  const terms = query.trim().split(/\s+/).filter(t => t.length > 2);
  let out = escaped;
  terms.forEach(term => {
    const re = new RegExp(escapeHtml(term).replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi');
    out = out.replace(re, m => `<mark class="bg-accent text-background px-0.5 rounded-sm font-medium">${m}</mark>`);
  });
  return out;
}

/**
 * A single "reason chip" — e.g. "Same launch: GPT-5 (5)". Click to expand
 * inline into a plain text/link list of the (server-capped) related items,
 * per GOV.UK's related_navigation pattern: a short list under the trigger,
 * not a card grid or graph visual. `total` may exceed `items.length` (the
 * backend caps items to 3-4) — the remainder renders as static "+N more"
 * text, since the backend doesn't send those extra items over the wire.
 */
const RelatedChip: React.FC<{ group: RelatedGroup }> = ({ group }) => {
  const [open, setOpen] = useState(false);
  const remaining = Math.max(0, group.total - group.items.length);

  return (
    <div className="flex flex-col gap-1.5 min-w-0">
      <button
        type="button"
        onClick={() => setOpen(o => !o)}
        aria-expanded={open}
        className={`inline-flex items-center gap-1 px-2 py-0.5 border text-[10px] font-mono uppercase tracking-wide transition-colors ${
          open
            ? 'bg-accent text-background border-accent'
            : 'bg-surface-2 border-border text-muted-foreground hover:text-accent hover:border-accent'
        }`}
      >
        {open ? <ChevronDown size={11} /> : <ChevronRight size={11} />}
        {group.label} ({group.total})
      </button>

      {open && (
        <div className="ml-1 pl-3 border-l border-border-strong flex flex-col gap-1.5 py-1">
          {group.items.map((item, i) => (
            <div key={i} className="text-[11px] font-sans text-muted-foreground leading-snug">
              <span className="text-[9px] font-mono uppercase text-muted-foreground mr-1.5">{item.source}</span>
              {item.excerpt}
              {item.excerpt.length >= 200 ? '…' : ''}
            </div>
          ))}
          {remaining > 0 && (
            <span className="text-[10px] font-mono text-muted-foreground">+{remaining} more</span>
          )}
        </div>
      )}
    </div>
  );
};

const CorpusResultCard: React.FC<ResultCardProps> = ({ doc, query = '' }) => {
  const relatedGroups = Object.entries(doc.related ?? {});

  return (
    <div className="bg-surface border border-border p-5 flex flex-col gap-4 group hover:border-border-strong transition-colors">
      <div className="flex justify-between items-center bg-surface">
        <div className="flex items-center gap-3">
          <span className="bg-surface-2 px-2 py-0.5 text-[10px] font-mono text-foreground uppercase border border-border">
            {doc.source}
          </span>
          <span className="text-[11px] font-mono text-muted-foreground">{doc.date}</span>
        </div>
        <div className="text-[11px] font-mono text-accent">
          SCORE: {doc.relevance.toFixed(2)}
        </div>
      </div>

      <div
        className="text-[13px] leading-relaxed text-foreground font-sans"
        dangerouslySetInnerHTML={{ __html: highlight(doc.excerpt, query) }}
      />

      {relatedGroups.length > 0 && (
        <div className="flex flex-col gap-2 mt-1 pt-3 border-t border-border">
          <span className="text-[10px] font-mono text-muted-foreground uppercase">Related</span>
          <div className="flex flex-wrap gap-2">
            {relatedGroups.map(([key, group]) => (
              <RelatedChip key={key} group={group} />
            ))}
          </div>
        </div>
      )}
    </div>
  );
};

export default CorpusResultCard;
