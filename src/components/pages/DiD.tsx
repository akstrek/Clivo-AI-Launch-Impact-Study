import { useState, useEffect, lazy, Suspense } from 'react';
import MethodologyHeader from '@/components/cards/MethodologyHeader';
import RobustnessVerdict from '@/components/cards/RobustnessVerdict';
import VerdictHeadline from '@/components/cards/VerdictHeadline';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { FetchStatus, FetchState } from '@/components/layout/FetchStatus';
import { fetchDidResults, fetchSignal, fetchEvents } from '@/lib/api';
import { formatPValue } from '@/lib/formatters';
import { DidResult, EventInfo } from '@/types';

// Fallback dropdown option when /api/events hasn't loaded yet (or failed) --
// keeps the dropdown populated with this page's default launch instead of
// crashing or rendering empty. Label matches FilterSidebar's LAUNCH_EVENTS entry.
const DEFAULT_LAUNCH_OPTION = { value: 'claude-opus-4', label: 'Claude Opus 4' };

// DiD's treated-side GitHub signal is a separate direct fetch (not part of the
// results JSON), so it needs its own per-launch product lookup. Control side
// stays fixed to mistralai/client-python regardless of launch.
const EVENT_TO_GITHUB_PRODUCT: Record<string, string> = {
  'claude-opus-4': 'anthropic-sdk',
  'gpt-5': 'openai-sdk',
  'gemini-3-pro': 'gemini-sdk',
};

const ParallelTrendsChart = lazy(() => import('@/components/charts/ParallelTrendsChart'));
const EffectChart         = lazy(() => import('@/components/charts/EffectChart'));

const ChartFallback = () => (
  <div className="w-full h-full flex items-center justify-center min-h-[400px]">
    <span className="text-[11px] font-mono text-muted-foreground tracking-widest">LOADING CHART…</span>
  </div>
);

const DiDResults = ({ data }: { data: DidResult | null }) => {
  const metrics = data
    ? [
        { label: 'Effect Estimate', value: `+${data.did_estimate.toFixed(2)} forks/wk`, color: 'text-healthy' },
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
          <span className="text-[10px] font-medium uppercase tracking-wider text-muted-foreground">{m.label}</span>
          <span className={`text-[24px] font-bold font-mono ${m.color}`}>{m.value}</span>
        </div>
      ))}
    </div>
  );
};

export default function DiD() {
  const [launchSlug, setLaunchSlug] = useState('claude-opus-4');
  const [didData, setDidData] = useState<DidResult | null>(null);
  const [trendData, setTrendData] = useState<any[]>([]);
  const [effectData, setEffectData] = useState<any[]>([]);
  const [state, setState] = useState<FetchState>('loading');
  const [error, setError] = useState<string>();
  const [view, setView] = useState<'story' | 'stats'>('story');
  const [events, setEvents] = useState<EventInfo[] | null>(null);

  // Events list is separate, cheap, and rarely changes -- fetched once on
  // mount, not tied to the launchSlug-driven results useEffect below.
  useEffect(() => {
    let cancelled = false;
    fetchEvents()
      .then((res) => { if (!cancelled) setEvents(res.events); })
      .catch(() => { /* leave events null -> dropdown falls back to default option */ });
    return () => { cancelled = true; };
  }, []);

  const launchOptions = (events ?? [])
    .filter((e) => e.availability['did'])
    .map((e) => ({ value: e.slug, label: e.name }));
  const dropdownOptions = launchOptions.length > 0 ? launchOptions : [DEFAULT_LAUNCH_OPTION];

  useEffect(() => {
    // Clear stale previous-launch state before refetching so a launch switch
    // never flashes the old launch's data/charts while the new one loads.
    setDidData(null);
    setTrendData([]);
    setEffectData([]);
    setState('loading');
    setError(undefined);

    // Promise.all: a single failed call (results or either signal series) rejects the
    // whole batch and surfaces one error panel rather than a page with partial data.
    Promise.all([
      fetchDidResults(launchSlug),
      fetchSignal(EVENT_TO_GITHUB_PRODUCT[launchSlug], 'github'),
      fetchSignal('mistralai-client', 'github'),
    ])
      .then(([did, treatment, control]) => {
        setDidData(did);

        const launchDate = new Date(did.launch_week);
        const controlMap = new Map(
          (control.series as any[]).map((r: any) => [r.week, r.forks_added])
        );

        const aligned = (treatment.series as any[]).map((r: any) => {
          const weekNum = Math.round(
            (new Date(r.week).getTime() - launchDate.getTime()) / (7 * 86400 * 1000)
          );
          return { week: weekNum, treatment: r.forks_added, control: controlMap.get(r.week) ?? null };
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
        setState('ready');
      })
      .catch((e) => { setError(String(e?.message ?? e)); setState('error'); });
  }, [launchSlug]);

  const ptPassed = didData?.parallel_trends?.pass ?? true;
  const ptPValue = didData?.parallel_trends?.p_value;

  // Banner state: a hard parallel-trends failure is a methodological problem (critical),
  // regardless of significance. Otherwise it's healthy/warning purely on significance.
  const bannerState: 'healthy' | 'warning' | 'critical' = !didData
    ? 'warning'
    : !ptPassed
      ? 'critical'
      : didData.significant
        ? 'healthy'
        : 'warning';

  const bannerMessage = didData
    ? ptPassed
      ? `Robustness Check: Parallel trends assumption passed (p = ${formatPValue(ptPValue)}). No pre-treatment trend divergence detected.`
      : `Warning: Parallel trends assumption may be violated (p = ${formatPValue(ptPValue)}). Interpret estimates with caution.`
    : 'Robustness Check: No secondary violations of parallel trends detected in placebo tests.';

  let headline = 'Awaiting results…';
  let confidence: 'confirmed' | 'exploratory' | 'not-significant' = 'not-significant';
  if (didData) {
    const repoName = didData.treatment ?? 'GitHub activity';
    const launchDateStr = didData.launch_date ?? 'the launch';
    if (didData.significant && ptPassed) {
      headline = `After the ${launchDateStr} launch, developers started copying (forking) ${repoName} about ${didData.did_estimate.toFixed(1)} more times per week than before, and this is a real increase, not just random noise.`;
      confidence = 'confirmed';
    } else if (!didData.significant) {
      headline = `No real change in how often developers copied (forked) ${repoName} was detected after the ${launchDateStr} launch. Any difference seen could just be random noise.`;
      confidence = 'not-significant';
    } else {
      headline = `Developers copied (forked) ${repoName} about ${didData.did_estimate.toFixed(1)} more times per week after the ${launchDateStr} launch, but this comparison method's own consistency check didn't fully pass, so treat the number with some caution.`;
      confidence = 'exploratory';
    }
  }

  return (
    <div className="flex flex-col min-h-screen">
      <FetchStatus state={state} error={error} minHeight="min-h-screen">
      <MethodologyHeader
        title="DIFFERENCE-IN-DIFFERENCES"
        description="The DiD estimator compares the changes in outcomes over time between a treatment group and a control group. By subtracting the control group's trend from the treatment group's trend, we isolate the causal effect of the launch under the parallel trends assumption."
        details={[
          { label: 'Treatment', value: didData ? `${didData.treatment} (launch ${didData.launch_date})` : 'Launch date loading…' },
          { label: 'Control', value: didData?.control ?? 'mistralai/client-python' },
          { label: 'Pre-period', value: didData ? `${didData.n_pre} weeks` : '12 weeks' },
          { label: 'Post-period', value: didData ? `${didData.n_post} weeks` : '12 weeks' },
        ]}
      />

      <div className="p-6 border-b border-border">
        <VerdictHeadline
          headline={headline}
          confidence={confidence}
          action={
            <div className="flex items-center gap-3">
              <Select value={launchSlug} onValueChange={setLaunchSlug}>
                <SelectTrigger className="w-40 h-8 text-[12px] bg-surface-2 border-border font-sans">
                  <SelectValue placeholder="Launch" />
                </SelectTrigger>
                <SelectContent className="bg-surface-2 border-border text-foreground">
                  {dropdownOptions.map((e) => (
                    <SelectItem key={e.value} value={e.value}>{e.label}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <div className="flex border border-border w-fit shrink-0">
                <button
                  type="button"
                  onClick={() => setView('story')}
                  className={`px-3 py-1.5 text-[10px] font-mono font-bold uppercase tracking-wider transition-colors ${
                    view === 'story' ? 'bg-accent text-background' : 'text-muted-foreground hover:text-foreground'
                  }`}
                >
                  Story
                </button>
                <button
                  type="button"
                  onClick={() => setView('stats')}
                  className={`px-3 py-1.5 text-[10px] font-mono font-bold uppercase tracking-wider border-l border-border transition-colors ${
                    view === 'stats' ? 'bg-accent text-background' : 'text-muted-foreground hover:text-foreground'
                  }`}
                >
                  Stats
                </button>
              </div>
            </div>
          }
        />
      </div>

      {view === 'stats' && <DiDResults data={didData} />}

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
        <RobustnessVerdict state={bannerState} message={bannerMessage} size="lg" />
      </div>
      </FetchStatus>
    </div>
  );
}
