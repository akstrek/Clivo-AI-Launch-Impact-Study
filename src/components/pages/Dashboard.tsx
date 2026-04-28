import { useState, useEffect, lazy, Suspense } from 'react';
import HeroMetricCard from '@/components/cards/HeroMetricCard';
import ResultCard from '@/components/cards/ResultCard';
import { HeroMetric, AnalysisSummary } from '@/types';
import { fetchSummary } from '@/lib/api';

const SignalExplorer = lazy(() => import('@/components/charts/SignalExplorer'));

const ChartFallback = () => (
  <div className="bg-surface border border-border w-full h-[450px] flex items-center justify-center">
    <span className="text-[11px] font-mono text-muted tracking-widest">LOADING CHART…</span>
  </div>
);

const METHOD_DISPLAY: Record<string, string> = {
  DiD: 'Difference-in-Differences',
  'CausalImpact (First-Diff OLS)': 'Causal Impact',
  'Synthetic Control': 'Synthetic Control',
};

const METHOD_LABEL: Record<string, string> = {
  DiD: 'DIFF-IN-DIFFERENCES',
  'CausalImpact (First-Diff OLS)': 'CAUSAL IMPACT',
  'Synthetic Control': 'SYNTHETIC CONTROL',
};

function fmtLift(lift: number, metric: string): string {
  const sign = lift > 0 ? '+' : '';
  if (metric.includes('stars')) return `${sign}${lift.toFixed(1)} stars/wk`;
  if (metric.includes('index')) return `${sign}${lift.toFixed(1)} pts`;
  if (metric.includes('posts')) return `${sign}${lift.toFixed(1)} posts/wk`;
  return `${sign}${lift.toFixed(2)}`;
}

function fmtCI(ci: number[] | null): string {
  if (!ci) return 'Permutation test';
  return `[${ci[0].toFixed(1)}, ${ci[1].toFixed(1)}]`;
}

const LOADING_METRICS: HeroMetric[] = [
  { id: '1', label: 'LOADING…', productName: '—', effectSize: '—', ci: '—', pValue: 0 },
  { id: '2', label: 'LOADING…', productName: '—', effectSize: '—', ci: '—', pValue: 0 },
  { id: '3', label: 'LOADING…', productName: '—', effectSize: '—', ci: '—', pValue: 0 },
  { id: '4', label: 'LOADING…', productName: '—', effectSize: '—', ci: '—', pValue: 0 },
];

export default function Dashboard() {
  const [summaryData, setSummaryData] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchSummary()
      .then(setSummaryData)
      .catch(console.error)
      .finally(() => setLoading(false));
  }, []);

  const heroMetrics: HeroMetric[] = summaryData
    ? [
        ...summaryData.launches.map((l: any, i: number) => ({
          id: String(i + 1),
          label: METHOD_LABEL[l.method] ?? l.method.toUpperCase(),
          productName: `${l.launch} — ${l.signal}`,
          effectSize: fmtLift(l.lift, l.metric),
          ci: fmtCI(l.ci_95),
          pValue: l.p_value ?? 0,
        })),
        {
          id: '4',
          label: 'TOTAL LAUNCHES',
          productName: 'Corpus 2023–2026',
          effectSize: String(summaryData.n_launches),
          ci: `${summaryData.launches.filter((l: any) => l.significant).length} significant`,
          pValue: 0,
        },
      ]
    : LOADING_METRICS;

  const summaries: AnalysisSummary[] = summaryData
    ? summaryData.launches.map((l: any) => ({
        method: METHOD_DISPLAY[l.method] ?? l.method,
        status: (l.significant ? 'significant' : 'not-significant') as 'significant' | 'not-significant' | 'pending',
        effectEstimate: fmtLift(l.lift, l.metric),
        ci: fmtCI(l.ci_95),
        pValue: l.p_value ?? 0,
        sampleSize: 0,
      }))
    : [];

  return (
    <div className="flex flex-col min-h-screen">
      {/* Top Section: Hero Metrics */}
      <div className="flex border-b border-border">
        {heroMetrics.map((metric, idx) => (
          <HeroMetricCard key={metric.id} metric={metric} isLast={idx === heroMetrics.length - 1} />
        ))}
      </div>

      {/* Middle Section: Signal Explorer */}
      <div className="p-6">
        <Suspense fallback={<ChartFallback />}>
          <SignalExplorer />
        </Suspense>
      </div>

      {/* Bottom Section: Result Summaries */}
      <div className="flex border-t border-border mt-auto">
        {summaries.map((summary) => (
          <ResultCard key={summary.method} summary={summary} />
        ))}
      </div>
    </div>
  );
}
