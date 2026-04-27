import HeroMetricCard from '@/components/cards/HeroMetricCard';
import SignalExplorer from '@/components/charts/SignalExplorer';
import ResultCard from '@/components/cards/ResultCard';
import { HeroMetric, AnalysisSummary } from '@/types';

const mockHeroMetrics: HeroMetric[] = [
  {
    id: '1',
    label: 'LARGEST LIFT',
    productName: 'Claude 4.0 Opus',
    effectSize: '+24.8%',
    ci: '[+21.2%, +28.4%]',
    pValue: 0.001,
    sparkline: [10, 15, 8, 20, 25, 30, 28, 35]
  },
  {
    id: '2',
    label: 'MOST DURABLE',
    productName: 'GPT-5 Launch',
    effectSize: '82.4%',
    ci: 'Wk-12 Retention',
    pValue: 0.005,
    sparkline: [40, 42, 41, 43, 45, 44, 46, 48]
  },
  {
    id: '3',
    label: 'FASTEST DECAY',
    productName: 'Llama 4 (8B)',
    effectSize: '2.4w',
    ci: 'Half-life index',
    pValue: 0.042,
    sparkline: [50, 40, 30, 20, 15, 10, 8, 5]
  },
  {
    id: '4',
    label: 'TOTAL LAUNCHES',
    productName: 'Corpus 2023-2025',
    effectSize: '142',
    ci: '1.2M signals tracked',
    pValue: 0.000,
  },
];

const mockSummaries: AnalysisSummary[] = [
  {
    method: 'Difference-in-Differences',
    status: 'significant',
    effectEstimate: '+12.4%',
    ci: '[+8.2%, +16.6%]',
    pValue: 0.004,
    sampleSize: 12400
  },
  {
    method: 'Causal Impact',
    status: 'significant',
    effectEstimate: '+14.2%',
    ci: '[+11.0%, +17.4%]',
    pValue: 0.001,
    sampleSize: 8500
  },
  {
    method: 'Synthetic Control',
    status: 'not-significant',
    effectEstimate: '+2.1%',
    ci: '[-1.2%, +5.4%]',
    pValue: 0.142,
    sampleSize: 4200
  }
];

export default function Dashboard() {
  return (
    <div className="flex flex-col min-h-screen">
      {/* Top Section: Hero Metrics */}
      <div className="flex border-b border-border">
        {mockHeroMetrics.map((metric, idx) => (
          <HeroMetricCard 
            key={metric.id} 
            metric={metric} 
            isLast={idx === mockHeroMetrics.length - 1} 
          />
        ))}
      </div>

      {/* Middle Section: Signal Explorer */}
      <div className="p-6">
        <SignalExplorer />
      </div>

      {/* Bottom Section: Result Summaries */}
      <div className="flex border-t border-border mt-auto">
        {mockSummaries.map((summary, idx) => (
          <ResultCard key={summary.method} summary={summary} />
        ))}
      </div>
    </div>
  );
}
