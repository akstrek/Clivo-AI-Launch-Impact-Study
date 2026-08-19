import React, { lazy, Suspense } from 'react';
import { BrowserRouter as Router, Routes, Route, Link } from 'react-router-dom';
import Navbar from './components/layout/Navbar';
import { ErrorBoundary } from './components/layout/ErrorBoundary';

const Dashboard        = lazy(() => import('./components/pages/Dashboard'));
const DiD              = lazy(() => import('./components/pages/DiD'));
const CausalImpact     = lazy(() => import('./components/pages/CausalImpact'));
const SyntheticControl = lazy(() => import('./components/pages/SyntheticControl'));
const Corpus           = lazy(() => import('./components/pages/Corpus'));
const Launchpad         = lazy(() => import('./components/pages/Launchpad'));

const PageFallback = () => (
  <div className="flex items-center justify-center min-h-screen bg-background">
    <span className="text-[11px] font-mono text-muted-foreground tracking-widest">LOADING…</span>
  </div>
);

const NotFound = () => (
  <div className="flex flex-col items-center justify-center gap-3 min-h-screen bg-background text-center p-6">
    <p className="text-[13px] font-mono font-bold tracking-widest text-muted-foreground">404 — PAGE NOT FOUND</p>
    <Link to="/" className="text-[12px] font-medium text-accent hover:underline">
      ← Back to Dashboard
    </Link>
  </div>
);

const wrap = (Page: React.ComponentType) => (
  <div className="animate-page-enter min-h-screen bg-background">
    <Suspense fallback={<PageFallback />}>
      <Page />
    </Suspense>
  </div>
);

export default function App() {
  return (
    <Router>
      <div className="flex flex-col min-h-screen overflow-x-hidden">
        <Navbar />
        <main className="flex-1 mt-14">
          {/* ErrorBoundary sits outside Suspense so it also catches lazy-chunk load failures. */}
          <ErrorBoundary>
            <Routes>
              <Route path="/"                 element={wrap(Dashboard)} />
              <Route path="/did"              element={wrap(DiD)} />
              <Route path="/causal-impact"    element={wrap(CausalImpact)} />
              <Route path="/synthetic-control" element={wrap(SyntheticControl)} />
              <Route path="/corpus"           element={wrap(Corpus)} />
              <Route path="/launchpad"        element={wrap(Launchpad)} />
              <Route path="*"                 element={<NotFound />} />
            </Routes>
          </ErrorBoundary>
        </main>
      </div>
    </Router>
  );
}
