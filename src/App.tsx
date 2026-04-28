import React, { lazy, Suspense } from 'react';
import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';
import Navbar from './components/layout/Navbar';

const Dashboard        = lazy(() => import('./components/pages/Dashboard'));
const DiD              = lazy(() => import('./components/pages/DiD'));
const CausalImpact     = lazy(() => import('./components/pages/CausalImpact'));
const SyntheticControl = lazy(() => import('./components/pages/SyntheticControl'));
const Corpus           = lazy(() => import('./components/pages/Corpus'));

const PageFallback = () => (
  <div className="flex items-center justify-center min-h-screen bg-background">
    <span className="text-[11px] font-mono text-muted tracking-widest">LOADING…</span>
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
          <Routes>
            <Route path="/"                 element={wrap(Dashboard)} />
            <Route path="/did"              element={wrap(DiD)} />
            <Route path="/causal-impact"    element={wrap(CausalImpact)} />
            <Route path="/synthetic-control" element={wrap(SyntheticControl)} />
            <Route path="/corpus"           element={wrap(Corpus)} />
          </Routes>
        </main>
      </div>
    </Router>
  );
}
