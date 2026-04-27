import React from 'react';
import { BrowserRouter as Router, Routes, Route, useLocation } from 'react-router-dom';
import { AnimatePresence, motion } from 'motion/react';
import Navbar from './components/layout/Navbar';
import Dashboard from './components/pages/Dashboard';
import DiD from './components/pages/DiD';
import CausalImpact from './components/pages/CausalImpact';
import SyntheticControl from './components/pages/SyntheticControl';
import Corpus from './components/pages/Corpus';

const PageWrapper = ({ children }: { children: React.ReactNode }) => (
  <motion.div
    initial={{ opacity: 0 }}
    animate={{ opacity: 1 }}
    exit={{ opacity: 0 }}
    transition={{ duration: 0.2 }}
    className="min-h-screen bg-background"
  >
    {children}
  </motion.div>
);

const AnimatedRoutes = () => {
  const location = useLocation();
  return (
    <AnimatePresence mode="wait">
      <Routes location={location}>
        <Route path="/" element={<PageWrapper><Dashboard /></PageWrapper>} />
        <Route path="/did" element={<PageWrapper><DiD /></PageWrapper>} />
        <Route path="/causal-impact" element={<PageWrapper><CausalImpact /></PageWrapper>} />
        <Route path="/synthetic-control" element={<PageWrapper><SyntheticControl /></PageWrapper>} />
        <Route path="/corpus" element={<PageWrapper><Corpus /></PageWrapper>} />
      </Routes>
    </AnimatePresence>
  );
};


export default function App() {
  return (
    <Router>
      <div className="flex flex-col min-h-screen overflow-x-hidden">
        <Navbar />
        <main className="flex-1 mt-14">
          <AnimatedRoutes />
        </main>
      </div>
    </Router>
  );
}

