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
import { fetchSyntheticControlResults, fetchEvents } from '@/lib/api';
import { SyntheticControlResult, SyntheticControlWeeklyRow, EventInfo } from '@/types';

// Fallback dropdown option when /api/events hasn't loaded yet (or failed) --
// keeps the dropdown populated with this page's default launch instead of
// crashing or rendering empty. Label matches FilterSidebar's LAUNCH_EVENTS entry.
const DEFAULT_LAUNCH_OPTION = { value: 'gemini-3-pro', label: 'Gemini 3 Pro' };

const CounterfactualChart = lazy(() => import('@/components/charts/CounterfactualChart'));
const DonorWeightsChart   = lazy(() => import('@/components/charts/DonorWeightsChart'));

const ChartFallback = ({ minH = 'min-h-[500px]' }: { minH?: string }) => (
  <div className={`w-full h-full flex items-center justify-center ${minH}`}>
    <span className="text-[11px] font-mono text-muted-foreground tracking-widest">LOADING CHART…</span>
  </div>
);

export default function SyntheticControl() {
  const [launchSlug, setLaunchSlug] = useState('gemini-3-pro');
  const [scData, setScData] = useState<SyntheticControlResult | null>(null);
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
    .filter((e) => e.availability['synthetic-control'])
    .map((e) => ({ value: e.slug, label: e.name }));
  const dropdownOptions = launchOptions.length > 0 ? launchOptions : [DEFAULT_LAUNCH_OPTION];

  useEffect(() => {
    // Clear stale previous-launch state before refetching so a launch switch
    // never flashes the old launch's data/charts while the new one loads.
    setScData(null);
    setState('loading');
    setError(undefined);

    fetchSyntheticControlResults(launchSlug)
      .then((d) => { setScData(d); setState('ready'); })
      .catch((e) => { setError(String(e?.message ?? e)); setState('error'); });
  }, [launchSlug]);

  const weekly: SyntheticControlWeeklyRow[] = scData?.weekly ?? [];

  const weightRows = scData
    ? Object.entries(scData.weights as Record<string, number>).map(([name, weight]) => ({ name, weight }))
    : [];

  const topDonors = [...weightRows].sort((a, b) => b.weight - a.weight).slice(0, 3);

  const milestones = scData && weekly.length > 0
    ? [
        { label: 'Week 1 Effect',  value: `+${weekly[0].gap.toFixed(0)} posts`,        sub: `p=${scData.permutation_p}` },
        { label: 'Week 4 Effect',  value: weekly[3] ? `+${weekly[3].gap.toFixed(0)} posts` : '—', sub: `p=${scData.permutation_p}` },
        { label: 'Week 12 Effect', value: `+${scData.week12_gap.toFixed(0)} posts`,     sub: `p=${scData.permutation_p}` },
      ]
    : [];

  // Verdict banner state. `synthetic_control.py` assigns `verdict` one of three literals:
  // "durable", "suggestive", "not_supported" (the fallback when the treated unit doesn't even
  // rank top of the donor pool under permutation testing). Within "suggestive" we further split
  // on `mspe_pass`: a failed pre-period fit gate means the counterfactual itself isn't trusted
  // (exploratory — hazard-stripe, "shown for transparency"), whereas a passed fit gate with a
  // non-significant effect is a plain, non-alarming warning.
  const verdictState: 'healthy' | 'warning' | 'critical' | 'exploratory' = !scData
    ? 'warning'
    : scData.verdict === 'durable'
      ? 'healthy'
      : scData.verdict === 'not_supported'
        ? 'critical'
        : !scData.mspe_pass
          ? 'exploratory'
          : 'warning';

  const verdictMessage = !scData
    ? 'Loading validity metrics…'
    : scData.verdict === 'durable'
      ? 'Durable: pre-period fit passed the target and the post-launch effect holds through week 12.'
      : scData.verdict === 'not_supported'
        ? `Not supported: ${scData.treated} does not rank top of its donor pool under permutation testing — no defensible causal claim can be made from this synthetic control.`
        : !scData.mspe_pass
          ? `Suggestive, not confirmed: pre-period fit gate failed (relative MSPE ${(scData.relative_mspe * 100).toFixed(1)}% vs. 5% target), so this counterfactual isn't trusted enough to call the effect durable — though ${scData.treated} still ranks top of ${scData.donors.length + 1} units, the strongest claim available with this donor pool.`
          : `Suggestive: pre-period fit passed, but the post-launch effect isn't statistically significant enough to call durable.`;

  let headline = 'Awaiting results…';
  let confidence: 'confirmed' | 'exploratory' | 'not-significant' = 'not-significant';
  if (scData) {
    if (scData.verdict === 'durable') {
      headline = `${scData.treated} posts rose an average of ${scData.mean_post_gap.toFixed(0)}/week after the ${scData.launch_date} launch. This is a durable effect that holds up against its synthetic control through week 12.`;
      confidence = 'confirmed';
    } else if (scData.verdict === 'suggestive') {
      headline = `${scData.treated} posts rose an average of ${scData.mean_post_gap.toFixed(0)}/week after the ${scData.launch_date} launch, but with only ${scData.donors.length} donor products the strongest statistical claim achievable is "top-ranked," not full significance.`;
      confidence = 'exploratory';
    } else {
      headline = `No statistically supportable lift was found in ${scData.treated} activity after the ${scData.launch_date} launch, because it did not rank top of its donor pool under permutation testing.`;
      confidence = 'not-significant';
    }
  }

  return (
    <div className="flex flex-col min-h-screen">
      <FetchStatus state={state} error={error} minHeight="min-h-screen">
      <MethodologyHeader
        title="SYNTHETIC CONTROL METHOD"
        description="Applied when a direct control group is unavailable. SCM creates a weighted combination of control products (the donor pool) that mimics the treated unit's behaviour before the launch. This synthetic unit provides the counterfactual estimate."
        details={[
          { label: 'Treatment',       value: scData ? `${scData.treated} (launch ${scData.launch_date})` : 'Launch date loading…' },
          { label: 'Signal',          value: 'HN Post Count (weekly)' },
          { label: 'Donor Pool',      value: scData ? scData.donors.join(', ') : '—' },
          { label: 'Pre-period RMSE', value: scData ? scData.pre_rmse.toFixed(2) : '—' },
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

      <div className="flex flex-col xl:flex-row flex-1">
        <div className="flex-1 border-r border-border min-h-[500px]">
          <Suspense fallback={<ChartFallback />}>
            <CounterfactualChart data={weekly} milestones={milestones} />
          </Suspense>
        </div>

        <div className="w-full xl:w-96 bg-surface border-l border-border flex flex-col">
          {view === 'stats' && (
            <>
              <div className="h-64 border-b border-border">
                <Suspense fallback={<ChartFallback minH="min-h-[256px]" />}>
                  <DonorWeightsChart weights={weightRows} />
                </Suspense>
              </div>

              <div className="p-6 bg-surface-2">
                <h3 className="text-card-label mb-4">Donor Insights ({scData ? `${scData.primary_variant} fit` : '—'})</h3>
                <div className="space-y-4">
                  {topDonors.length > 0 ? topDonors.map((donor: any) => (
                    <div key={donor.name} className="flex flex-col border-l-2 border-border pl-3 py-1 gap-1">
                      <div className="flex justify-between items-baseline">
                        <span className="text-[13px] font-medium text-foreground">{donor.name}</span>
                        <span className="text-[12px] font-mono text-accent">
                          {`${(donor.weight * 100).toFixed(1)}%`}
                        </span>
                      </div>
                      <span className="text-[11px] text-muted-foreground">
                        {donor.weight === 1.0
                          ? 'Sole synthetic donor (SLSQP solution)'
                          : donor.weight === 0
                          ? 'Inactive donor (weight = 0)'
                          : 'Partial donor'}
                      </span>
                    </div>
                  )) : (
                    <span className="text-[11px] text-muted-foreground">Loading donor weights…</span>
                  )}
                </div>
              </div>
            </>
          )}

          <div className="p-6 flex-1 bg-surface-2">
            <span className="text-card-label text-muted-foreground block mb-2">VALIDITY CHECK</span>
            {scData ? (
              <div className="space-y-3">
                <RobustnessVerdict state={verdictState} message={verdictMessage} size="lg" />
                {view === 'stats' && (
                  <div className="space-y-2 pt-1">
                    <p className="text-[11px] leading-relaxed text-foreground">
                      Relative MSPE: {(scData.relative_mspe * 100).toFixed(1)}%{' '}
                      <span className={scData.mspe_pass ? 'text-healthy' : 'text-warning'}>
                        ({scData.mspe_pass ? 'PASS < 5% target' : 'WARN ≥ 5% target — fit gate failed'})
                      </span>
                    </p>
                    <p className="text-[11px] leading-relaxed text-foreground">
                      Permutation p = {scData.permutation_p} (min achievable p = {scData.min_p} with only 5 units —
                      {scData.top_ranked ? ' treated ranks top of 5, the strongest available claim' : ' treated does not rank top'}).
                    </p>
                    <p className="text-[11px] leading-relaxed text-foreground">
                      Mean post-gap: +{scData.mean_post_gap.toFixed(1)} posts/wk. Week-12 gap: +{scData.week12_gap} posts.
                    </p>
                    {scData.inference_note && (
                      <p className="text-[10px] leading-relaxed text-muted-foreground italic">{scData.inference_note}</p>
                    )}
                  </div>
                )}
              </div>
            ) : (
              <p className="text-[11px] leading-relaxed text-muted-foreground">Loading validity metrics…</p>
            )}
          </div>
        </div>
      </div>
      </FetchStatus>
    </div>
  );
}
