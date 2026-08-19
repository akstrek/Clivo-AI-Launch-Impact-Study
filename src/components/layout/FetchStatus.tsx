import React from 'react';

export type FetchState = 'loading' | 'error' | 'ready';

interface Props {
  state: FetchState;
  error?: string;
  children: React.ReactNode;
  /** Optional min-height so the panel doesn't collapse the layout. Defaults to a full chart-sized area. */
  minHeight?: string;
}

/**
 * Shared tri-state fetch wrapper. Pages/components pass their current fetch lifecycle
 * (`loading` | `error` | `ready`) and this renders the matching panel instead of the
 * caller having to fabricate fallback data for the non-ready states.
 */
export function FetchStatus({ state, error, children, minHeight = 'min-h-[400px]' }: Props) {
  if (state === 'loading') {
    return (
      <div className={`w-full ${minHeight} flex items-center justify-center`}>
        <span className="text-[11px] font-mono text-muted-foreground tracking-widest">LOADING DATA…</span>
      </div>
    );
  }

  if (state === 'error') {
    return (
      <div
        role="alert"
        className={`w-full ${minHeight} flex flex-col items-center justify-center gap-2 border border-critical/30 bg-critical/5 p-6 text-center`}
      >
        <p className="text-[11px] font-mono font-bold tracking-widest text-critical">DATA UNAVAILABLE</p>
        <p className="text-xs font-mono text-muted-foreground max-w-md">
          {error ?? 'The results API could not be reached.'}
        </p>
      </div>
    );
  }

  return <>{children}</>;
}
