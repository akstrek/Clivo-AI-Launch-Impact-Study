import { useState, Fragment } from 'react';
import GlossaryTerm from './GlossaryTerm';

interface MethodologyHeaderProps {
  title: string;
  description: string;
  details: {
    label: string;
    value: string;
  }[];
  /** Whether the details panel starts open. Optional — defaults to `false` (collapsed);
   *  existing callers that don't pass it keep working unchanged. */
  defaultExpanded?: boolean;
}

// Plain-language definitions for technical terms that appear in the per-page methodology
// copy passed in via `description`. Keys are matched case-insensitively as literal phrases;
// longer phrases are tried first so e.g. "parallel trends assumption" wins over the shorter
// "parallel trends" when both would match.
const GLOSSARY: Record<string, string> = {
  'r²': 'The share of variance the model explains in the pre-period data. Higher means the counterfactual is a tighter fit before the launch.',
  'p-value': 'The probability of seeing an effect this large (or larger) if there were truly no effect at all. Small values (conventionally < 0.05) suggest the result is unlikely to be noise.',
  'permutation p-value': 'A significance check that reruns the same estimate on every untreated donor as if it were the treated unit, then asks how often a gap this large arises purely by chance.',
  'parallel trends assumption': "The core DiD assumption that, absent the launch, the treatment and control groups would have moved in step over time. If pre-period trends diverge, the causal read is unreliable.",
  'parallel trends': "The assumption that, absent the launch, the treatment and control groups would have moved in step over time. If pre-period trends diverge, the causal read is unreliable.",
  'mspe': 'Mean Squared Prediction Error — how far the synthetic control’s pre-period path sits, on average, from the treated unit’s actual path. Lower means a tighter pre-period fit.',
  'first-differenced ols': 'A regression run on period-to-period changes (deltas) instead of raw levels, which cancels out any fixed offset or scaling difference between the treated and control series.',
  'first-diff r²': 'R² measured on period-to-period changes rather than raw levels — how well the model explains the month-to-month movement, not just the overall trend.',
  'counterfactual': 'The estimated path a metric would have followed with no launch — the baseline every effect estimate is measured against.',
  'donor pool': "The set of untreated products combined, via fitted weights, into the synthetic control's counterfactual.",
  'scm': "Synthetic Control Method — builds a weighted blend of untreated “donor” units that mimics the treated unit before the launch, then uses that blend as the counterfactual after.",
  'placebo': "A robustness check that reruns the same method on a unit that wasn't actually treated, to see whether it falsely detects an effect anyway.",
};

const GLOSSARY_PATTERN = new RegExp(
  `(${Object.keys(GLOSSARY)
    .sort((a, b) => b.length - a.length)
    .map((term) => term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
    .join('|')})`,
  'gi'
);

function renderWithGlossary(text: string) {
  return text.split(GLOSSARY_PATTERN).map((part, i) => {
    const definition = GLOSSARY[part.toLowerCase()];
    if (!definition) return <Fragment key={i}>{part}</Fragment>;
    return (
      <GlossaryTerm key={i} term={part} definition={definition}>
        {part}
      </GlossaryTerm>
    );
  });
}

const MethodologyHeader = ({ title, description, details, defaultExpanded = false }: MethodologyHeaderProps) => {
  const [expanded, setExpanded] = useState(defaultExpanded);

  return (
    <div className="bg-surface border-b border-border">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        aria-expanded={expanded}
        className="w-full flex items-center justify-between gap-4 p-6 text-left cursor-pointer"
      >
        <h1 className="text-[20px] font-bold font-mono text-accent uppercase tracking-tight">
          {title}
        </h1>
        <svg
          className={`w-4 h-4 flex-shrink-0 text-muted-foreground transition-transform ${expanded ? 'rotate-180' : ''}`}
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
        >
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
        </svg>
      </button>

      {expanded && (
        <div className="px-6 pb-6 flex flex-col gap-6">
          <div className="max-w-2xl">
            <p className="text-[13px] text-foreground font-sans leading-relaxed">
              {renderWithGlossary(description)}
            </p>
          </div>

          <div className="flex gap-12">
            {details.map((detail) => (
              <div key={detail.label} className="flex flex-col gap-1">
                <span className="text-[10px] font-medium uppercase tracking-[0.05em] text-muted-foreground">
                  {detail.label}
                </span>
                <span className="text-[13px] font-medium text-foreground">
                  {detail.value}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};

export default MethodologyHeader;
