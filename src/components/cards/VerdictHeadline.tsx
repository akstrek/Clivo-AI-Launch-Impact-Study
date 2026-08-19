import React from 'react';

type Confidence = 'confirmed' | 'exploratory' | 'not-significant';

// Design choice: a single pre-composed `headline` string + a `confidence` badge, rather than
// raw ingredients (metric/direction/magnitude/significant). DiD (forks/wk + parallel-trends
// caveat), CausalImpact (Trends index points + model-quality/placebo caveats) and
// SyntheticControl (posts/wk + a three-way durable/suggestive/not-supported verdict) each carry
// enough method-specific nuance that no generic template reliably composes a faithful sentence
// for all three — each page already has everything it needs to phrase its own headline, and
// `confidence` maps 1:1 onto the same three-state read as RobustnessVerdict's healthy/
// exploratory/not-significant cases, keeping the badge vocabulary consistent across the app.
export interface VerdictHeadlineProps {
  /** Plain-language sentence, e.g. "Forks rose ~5/week after the launch — a real,
   *  statistically significant effect." */
  headline: string;
  confidence: Confidence;
  /** Rendered on the same line as the confidence badge, right-aligned -- the
   *  per-page launch-event dropdown, so switching launches sits next to the
   *  verdict it changes rather than at the bottom of the page. */
  action?: React.ReactNode;
  className?: string;
}

const CONFIDENCE_STYLES: Record<Confidence, { label: string; color: string }> = {
  confirmed: { label: 'CONFIRMED', color: 'text-healthy border-healthy' },
  exploratory: { label: 'EXPLORATORY', color: 'text-warning border-warning' },
  'not-significant': { label: 'NOT SIGNIFICANT', color: 'text-critical border-critical' },
};

const VerdictHeadline: React.FC<VerdictHeadlineProps> = ({ headline, confidence, action, className = '' }) => {
  const styles = CONFIDENCE_STYLES[confidence];

  return (
    <div className={`flex flex-col gap-3 ${className}`}>
      <div className="flex items-center justify-between gap-4">
        <span className={`text-[10px] font-mono font-bold tracking-wider px-2 py-0.5 border w-fit ${styles.color}`}>
          {styles.label}
        </span>
        {action}
      </div>
      <h2 className="text-hero font-mono text-foreground leading-tight">{headline}</h2>
    </div>
  );
};

export default VerdictHeadline;
