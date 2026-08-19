import React from 'react';

interface Props {
  children: React.ReactNode;
}

interface State {
  err?: Error;
}

/**
 * React error boundaries must be class components — hooks cannot catch render errors.
 * This must be mounted OUTSIDE any <Suspense> boundary so it also catches lazy-chunk
 * load failures (a failed dynamic import throws during Suspense's render, not after).
 */
export class ErrorBoundary extends React.Component<Props, State> {
  // Explicit type-only declarations (no runtime emit, since useDefineForClassFields is
  // false) — this project doesn't ship @types/react, so React.Component resolves as an
  // untyped base class and TS won't otherwise know `this.props`/`this.state` exist.
  declare props: Props;
  state: State = {};

  static getDerivedStateFromError(err: Error): State {
    return { err };
  }

  componentDidCatch(err: Error, info: React.ErrorInfo) {
    console.error('ErrorBoundary caught an error:', err, info);
  }

  render() {
    if (this.state.err) {
      return (
        <div
          role="alert"
          className="flex flex-col items-center justify-center gap-3 min-h-screen bg-background text-center p-6"
        >
          <p className="text-[13px] font-mono font-bold tracking-widest text-critical">RENDER ERROR</p>
          <p className="text-xs font-mono text-muted-foreground max-w-md">{this.state.err.message}</p>
          <a href="/" className="text-[12px] font-medium text-accent hover:underline mt-2">
            ← Back to Dashboard
          </a>
        </div>
      );
    }
    return this.props.children;
  }
}
