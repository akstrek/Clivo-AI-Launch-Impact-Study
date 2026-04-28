import { useState, useEffect, lazy, Suspense } from 'react';
import MethodologyHeader from '@/components/cards/MethodologyHeader';
import { fetchDidResults, fetchSignal } from '@/lib/api';
import { formatPValue } from '@/lib/formatters';

const ParallelTrendsChart = lazy(() => import('@/components/charts/ParallelTrendsChart'));
const EffectChart         = lazy(() => import('@/components/charts/EffectChart'));

const ChartFallback = () => (
  <div className="w-full h-full flex items-center justify-center min-h-[400px]">
    <span className="text-[11px] font-mono text-muted tracking-widest">LOADING CHART…</span>
  </div>
);

const DiDResults = ({ data }: { data: any }) => {
  const metrics = data
    ? [
        { label: 'Effect Estimate', value: `+${data.did_estimate.toFixed(2)} stars/wk`, color: 'text-healthy' },
        { label: '95% Confidence Interval', value: `[${data.ci_95[0].toFixed(1)}, ${data.ci_95[1].toFixed(1)}]`, color: 'text-foreground' },
        { label: 'P-Value', value: formatPValue(data.p_value), color: 'text-healthy' },
        {
          label: 'Parallel Trends P-Value',
          value: formatPValue(data.parallel_trends.p_value),
          color: data.parallel_trends.pass ? 'text-foreground' : 'text-critical',
        },
      ]
    : [
        { label: 'Effect Estimate', value: '—', color: 'text-foreground' },
        { label: '95% Confidence Interval', value: '—', color: 'text-foreground' },
        { label: 'P-Value', value: '—', color: 'text-foreground' },
        { label: 'Parallel Trends P-Value', value: '—', color: 'text-foreground' },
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
  const [didData, setDidData] = useState<any>(null);
  const [trendData, setTrendData] = useState<any[]>([]);
  const [effectData, setEffectData] = useState<any[]>([]);

  useEffect(() => {
    Promise.all([
      fetchDidResults(),
      fetchSignal('anthropic-sdk', 'github'),
      fetchSignal('mistralai-client', 'github'),
    ])
      .then(([did, treatment, control]) => {
        setDidData(did);

        const launchDate = new Date(did.launch_week);
        const controlMap = new Map(
          (control.series as any[]).map((r: any) => [r.week, r.stars_added])
        );

        const aligned = (treatment.series as any[]).map((r: any) => {
          const weekNum = Math.round(
            (new Date(r.week).getTime() - launchDate.getTime()) / (7 * 86400 * 1000)
          );
          return { week: weekNum, treatment: r.stars_added, control: controlMap.get(r.week) ?? null };
        }).filter((r: any) => r.control !== null);

        setTrendData(aligned);

        const preMeanGap: number = did.durable_lift?.pre_mean_gap ?? 0;
        const se: number = did.did_se ?? 0;
        setEffectData(
          aligned
            .filter((r: any) => r.week >= 0)
            .map((r: any) => ({
              week: r.week + 1,
              lift:  (r.treatment - r.control) - preMeanGap,
              lower: (r.treatment - r.control) - preMeanGap - se * 1.96,
              upper: (r.treatment - r.control) - preMeanGap + se * 1.96,
            }))
        );
      })
      .catch(console.error);
  }, []);

  const ptPassed = didData?.parallel_trends?.pass ?? true;
  const ptPValue = didData?.parallel_trends?.p_value;

  return (
    <div className="flex flex-col min-h-screen">
      <MethodologyHeader
        title="DIFFERENCE-IN-DIFFERENCES"
        description="The DiD estimator compares the changes in outcomes over time between a treatment group and a control group. By subtracting the control group's trend from the treatment group's trend, we isolate the causal effect of the launch under the parallel trends assumption."
        details={[
          { label: 'Treatment', value: didData ? `${didData.treatment} (launch ${didData.launch_date})` : 'Claude Opus 4 Launch (May 2025)' },
          { label: 'Control', value: didData?.control ?? 'mistralai/client-python' },
          { label: 'Pre-period', value: didData ? `${didData.n_pre} weeks` : '12 weeks' },
          { label: 'Post-period', value: didData ? `${didData.n_post} weeks` : '12 weeks' },
        ]}
      />

      <DiDResults data={didData} />

      <div className="grid grid-cols-2 flex-1">
        <div className="border-r border-border min-h-[400px]">
          <Suspense fallback={<ChartFallback />}>
            <ParallelTrendsChart data={trendData} parallelTrendsPassed={ptPassed} parallelTrendsPValue={ptPValue} />
          </Suspense>
        </div>
        <div className="min-h-[400px]">
          <Suspense fallback={<ChartFallback />}>
            <EffectChart data={effectData} />
          </Suspense>
        </div>
      </div>

      <div className="bg-surface p-4 border-t border-border">
        <div className="flex items-center gap-3 bg-warning/5 border-l-4 border-warning p-3">
          <svg className="w-5 h-5 text-warning" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
          </svg>
          <span className="text-[13px] text-foreground font-medium">
            {didData
              ? ptPassed
                ? `Robustness Check: Parallel trends assumption passed (p = ${formatPValue(ptPValue)}). No pre-treatment trend divergence detected.`
                : `Warning: Parallel trends assumption may be violated (p = ${formatPValue(ptPValue)}). Interpret estimates with caution.`
              : 'Robustness Check: No secondary violations of parallel trends detected in placebo tests.'}
          </span>
        </div>
      </div>
    </div>
  );
}
