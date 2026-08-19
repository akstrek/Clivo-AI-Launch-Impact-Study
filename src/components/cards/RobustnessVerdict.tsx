import React, { useId } from 'react';

type VerdictState = 'healthy' | 'warning' | 'critical' | 'exploratory';

export interface RobustnessVerdictProps {
  /**
   * `healthy`     — significant AND passes all robustness checks.
   * `warning`     — not significant, or a minor check failed, but nothing is broken.
   * `critical`    — a hard methodological failure (e.g. parallel trends violated).
   * `exploratory` — the result fails its OWN robustness/placebo check (the method doesn't
   *                 trust its own output). Rendered as dashed border + hazard-stripe fill so
   *                 it reads as "uncertain / under revision," not as a confident negative
   *                 finding the way `critical` does.
   */
  state: VerdictState;
  /** Verdict copy. Ignored if `children` is passed instead. */
  message?: string;
  children?: React.ReactNode;
  /** Overrides the default triangle-alert icon. */
  icon?: React.ReactNode;
  /** `lg` scales icon/text/padding up ~10% over the `default` size. */
  size?: 'default' | 'lg';
  className?: string;
}

const STATE_STYLES: Record<VerdictState, { border: string; bg: string; icon: string; text: string }> = {
  healthy: { border: 'border-healthy', bg: 'bg-healthy/5', icon: 'text-healthy', text: 'text-foreground' },
  warning: { border: 'border-warning', bg: 'bg-warning/5', icon: 'text-warning', text: 'text-foreground' },
  critical: { border: 'border-critical', bg: 'bg-critical/5', icon: 'text-critical', text: 'text-foreground' },
  exploratory: { border: 'border-warning', bg: 'bg-surface-2', icon: 'text-warning', text: 'text-foreground/70' },
};

const SIZE_STYLES: Record<'default' | 'lg', { icon: string; text: string; padding: string; gap: string }> = {
  default: { icon: 'w-5 h-5', text: 'text-[13px]', padding: 'p-3', gap: 'gap-3' },
  lg: { icon: 'w-[22px] h-[22px]', text: 'text-[14px]', padding: 'p-[13px]', gap: 'gap-[13px]' },
};

const DEFAULT_ICON = (iconSize: string) => (
  <svg className={`${iconSize} flex-shrink-0`} fill="none" viewBox="0 0 24 24" stroke="currentColor">
    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
  </svg>
);

const RobustnessVerdict: React.FC<RobustnessVerdictProps> = ({ state, message, children, icon, size = 'default', className = '' }) => {
  const styles = STATE_STYLES[state];
  const sizeStyles = SIZE_STYLES[size];
  const patternId = useId();
  const isExploratory = state === 'exploratory';

  return (
    <div
      className={`relative flex items-center ${sizeStyles.gap} ${sizeStyles.padding} border-l-4 overflow-hidden ${styles.border} ${styles.bg} ${
        isExploratory ? 'border-dashed' : ''
      } ${className}`}
    >
      {isExploratory && (
        <svg className="absolute inset-0 w-full h-full pointer-events-none" aria-hidden="true">
          <defs>
            <pattern id={patternId} width="10" height="10" patternTransform="rotate(45)" patternUnits="userSpaceOnUse">
              <line x1="0" y1="0" x2="0" y2="10" stroke="var(--color-warning)" strokeOpacity="0.12" strokeWidth="4" />
            </pattern>
          </defs>
          <rect width="100%" height="100%" fill={`url(#${patternId})`} />
        </svg>
      )}
      <span className={`relative ${styles.icon}`}>{icon ?? DEFAULT_ICON(sizeStyles.icon)}</span>
      <span className={`relative ${sizeStyles.text} font-medium ${styles.text}`}>{children ?? message}</span>
    </div>
  );
};

export default RobustnessVerdict;
