import MethodologyHeader from '@/components/cards/MethodologyHeader';
import ParallelTrendsChart from '@/components/charts/ParallelTrendsChart';
import EffectChart from '@/components/charts/EffectChart';

const DiDResults = () => {
  const metrics = [
    { label: 'Effect Estimate', value: '+14.2%', color: 'text-healthy' },
    { label: '95% Confidence Interval', value: '[+11.8%, +16.6%]', color: 'text-foreground' },
    { label: 'P-Value', value: '0.002', color: 'text-healthy' },
    { label: 'Parallel Trends P-Value', value: '0.421', color: 'text-foreground' },
  ];

  return (
    <div className="grid grid-cols-4 border-b border-border">
      {metrics.map((m, idx) => (
        <div key={m.label} className={`bg-surface-2 p-6 flex flex-col gap-2 ${idx < 3 ? 'border-r border-border' : ''}`}>
          <span className="text-[10px] font-medium uppercase tracking-wider text-muted">{m.label}</span>
          <span className={`text-[24px] font-bold font-mono ${m.color}`}>{m.value}</span>
        </div>
      ))}
    </div>
  );
};

export default function DiD() {
  return (
    <div className="flex flex-col min-h-screen">
      <MethodologyHeader 
        title="DIFFERENCE-IN-DIFFERENCES" 
        description="The DiD estimator compares the changes in outcomes over time between a treatment group and a control group. By subtracting the control group's trend from the treatment group's trend, we isolate the causal effect of the launch under the parallel trends assumption."
        details={[
          { label: 'Treatment', value: 'Claude Opus 4 Launch (May 2025)' },
          { label: 'Signal', value: 'GitHub Stars (Verified)' },
          { label: 'Pre-period', value: '12 weeks' },
          { label: 'Post-period', value: '12 weeks' },
        ]}
      />

      <DiDResults />

      <div className="grid grid-cols-2 flex-1">
        <div className="border-r border-border min-h-[400px]">
          <ParallelTrendsChart />
        </div>
        <div className="min-h-[400px]">
          <EffectChart />
        </div>
      </div>
      
      {/* Warning example for parallel trends failure */}
      <div className="bg-surface p-4 border-t border-border">
        <div className="flex items-center gap-3 bg-warning/5 border-l-4 border-warning p-3">
          <svg className="w-5 h-5 text-warning" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
          </svg>
          <span className="text-[13px] text-foreground font-medium">
            Robustness Check: No secondary violations of parallel trends detected in placebo tests.
          </span>
        </div>
      </div>
    </div>
  );
}
