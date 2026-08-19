import { useState, useEffect, lazy, Suspense } from 'react';
import MethodologyHeader from '@/components/cards/MethodologyHeader';
import RobustnessVerdict from '@/components/cards/RobustnessVerdict';
import VerdictHeadline from '@/components/cards/VerdictHeadline';
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from "@/components/ui/table";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { FetchStatus, FetchState } from '@/components/layout/FetchStatus';
import { fetchCausalImpactResults, fetchEvents } from '@/lib/api';
import { CausalImpactResult, CausalImpactMonthlyRow, CausalImpactPlaceboTest, EventInfo } from '@/types';

// Fallback dropdown option when /api/events hasn't loaded yet (or failed) --
// keeps the dropdown populated with this page's default launch instead of
// crashing or rendering empty. Label matches FilterSidebar's LAUNCH_EVENTS entry.
const DEFAULT_LAUNCH_OPTION = { value: 'gpt-5', label: 'GPT-5' };

const CausalImpactCharts = lazy(() => import('@/components/charts/CausalImpactCharts'));

const ChartFallback = () => (
  <div className="flex items-center justify-center h-[720px]">
    <span className="text-[11px] font-mono text-muted-foreground tracking-widest">LOADING CHARTS…</span>
  </div>
);

export default function CausalImpact() {
  const [launchSlug, setLaunchSlug] = useState('gpt-5');
  const [ciData, setCiData] = useState<CausalImpactResult | null>(null);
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
    .filter((e) => e.availability['causal-impact'])
    .map((e) => ({ value: e.slug, label: e.name }));
  const dropdownOptions = launchOptions.length > 0 ? launchOptions : [DEFAULT_LAUNCH_OPTION];

  useEffect(() => {
    // Clear stale previous-launch state before refetching so a launch switch
    // never flashes the old launch's data/charts while the new one loads.
    setCiData(null);
    setState('loading');
    setError(undefined);

    fetchCausalImpactResults(launchSlug)
      .then((d) => { setCiData(d); setState('ready'); })
      .catch((e) => { setError(String(e?.message ?? e)); setState('error'); });
  }, [launchSlug]);

  const launchLabel = dropdownOptions.find((e) => e.value === launchSlug)?.label ?? 'this launch';

  const monthly: CausalImpactMonthlyRow[] = ciData?.monthly ?? [];
  const placeboTests: CausalImpactPlaceboTest[] = ciData?.placebo_tests ?? [];
  const primaryModel: string | undefined = ciData?.primary_model;
  const r2Pass: boolean | undefined = ciData?.model_quality?.r2_pass;
  const placeboPass: boolean | undefined = ciData?.placebo_pass;
  const covAdj = ciData?.model_quality?.covariate_adjusted;
  const fPValue: number | undefined = ciData?.model_quality?.covariates_f_pvalue;

  const tableData = ciData
    ? [
        {
          period: 'Month 1',
          actual: String(monthly[0]?.actual ?? '—'),
          effect: monthly[0] ? (monthly[0].effect > 0 ? '+' : '') + monthly[0].effect.toFixed(1) : '—',
        },
        {
          period: 'Month 4',
          actual: String(monthly[3]?.actual ?? '—'),
          effect: monthly[3] ? (monthly[3].effect > 0 ? '+' : '') + monthly[3].effect.toFixed(1) : '—',
        },
        {
          period: `Month ${monthly.length} (latest)`,
          actual: String(monthly[monthly.length - 1]?.actual ?? '—'),
          effect: monthly[monthly.length - 1]
            ? (monthly[monthly.length - 1].effect > 0 ? '+' : '') + monthly[monthly.length - 1].effect.toFixed(1)
            : '—',
        },
        {
          period: 'Mean Effect',
          actual: '—',
          effect: ciData ? (ciData.mean_effect > 0 ? '+' : '') + ciData.mean_effect.toFixed(2) : '—',
        },
      ]
    : [
        { period: 'Month 1', actual: '—', effect: '—' },
        { period: 'Month 4', actual: '—', effect: '—' },
        { period: 'Latest Month', actual: '—', effect: '—' },
        { period: 'Mean Effect', actual: '—', effect: '—' },
      ];

  // Plain-language headline + confidence badge (VerdictHeadline). Mirrors the
  // 3-state vocabulary RobustnessVerdict's healthy/exploratory/warning cases use:
  // 'confirmed' only when the effect clears every gate; 'exploratory' when the
  // model fell back to the naive baseline or pre-period fit is weak (the current
  // real-data case); 'not-significant' for a clean model that simply found no effect.
  let confidence: 'confirmed' | 'exploratory' | 'not-significant' = 'not-significant';
  let headline = 'Awaiting results…';
  if (ciData) {
    const treatedLabel = ciData.treated_series;
    if (ciData.insufficient_post_period_data) {
      confidence = 'exploratory';
      headline = `Not enough post-launch data has accumulated yet for ${treatedLabel} search interest to draw a reliable conclusion about the ${launchLabel} launch's effect.`;
    } else if (ciData.significant) {
      confidence = 'confirmed';
      headline = `${treatedLabel} search interest shifted ~${ciData.mean_effect.toFixed(1)} points after the ${launchLabel} launch. This is a statistically robust effect.`;
    } else if (!r2Pass || primaryModel === 'naive_baseline') {
      confidence = 'exploratory';
      headline = `No statistically robust shift in ${treatedLabel} search interest was detected after the ${launchLabel} launch. The estimated effect doesn't clear this method's own reliability bar.`;
    } else {
      confidence = 'not-significant';
      headline = `No statistically significant shift in ${treatedLabel} search interest was detected after the ${launchLabel} launch (mean effect ${ciData.mean_effect.toFixed(1)} pts, 95% CI includes 0).`;
    }
  }

  // Bottom banner state. Order matters: a placebo-battery failure (critical) is a
  // real red flag and takes priority over exploratory, since a method that flags
  // effects on untreated series can't be trusted even if its own fit looks fine.
  // exploratory: pre-period fit is weak and/or the naive-baseline fallback kicked
  // in — the analysis doesn't trust its own covariate-adjusted output. This is the
  // current real state of the data.
  // warning: clean model (R² passes), just no significant effect.
  // healthy: significant effect that cleared every gate.
  type BannerState = 'healthy' | 'warning' | 'critical' | 'exploratory';
  let bannerState: BannerState = 'warning';
  let bannerMessage = 'Model Quality Check: Loading diagnostics…';
  if (ciData) {
    if (ciData.insufficient_post_period_data) {
      bannerState = 'exploratory';
      bannerMessage = `Exploratory: Not enough post-launch data has accumulated yet (${ciData.n_post_months} post-launch month${ciData.n_post_months === 1 ? '' : 's'}) to draw a reliable conclusion. Revisit this analysis once more post-period months are available.`;
    } else if (!placeboPass) {
      bannerState = 'critical';
      const failed = placeboTests.filter((t) => !t.pass);
      const failedDesc = failed
        .map((t) => `${t.series} vs ${t.against} (effect ${t.mean_effect > 0 ? '+' : ''}${t.mean_effect.toFixed(2)}, CI [${t.ci_95[0].toFixed(1)}, ${t.ci_95[1].toFixed(1)}])`)
        .join('; ');
      bannerMessage = `Critical: Placebo battery failed — ${failedDesc || 'a placebo test on an untreated series detected a significant "effect"'}. The method flags effects even where none should exist, so the primary result cannot be trusted as causal.`;
    } else if (!r2Pass || primaryModel === 'naive_baseline') {
      bannerState = 'exploratory';
      const r2Text = `first-diff R² = ${ciData.model_quality?.first_diff_r2?.toFixed(3)} < 0.30`;
      const fallbackText = primaryModel === 'naive_baseline'
        ? ` and covariates were not jointly significant (F-test p = ${fPValue?.toFixed(3) ?? '—'}), so the naive baseline (no covariates) is used as the primary model instead of the covariate-adjusted one`
        : '';
      const caveat = ciData.model_quality?.caveat ?? '';
      const donorPoolCaveat = ciData.model_quality?.donor_pool_caveat ?? '';
      bannerMessage = `Exploratory: Pre-period model fit is weak (${r2Text})${fallbackText}. ${caveat} ${donorPoolCaveat} Placebo battery passed, so treat this result as exploratory rather than confidently causal.`;
    } else if (!ciData.significant) {
      bannerState = 'warning';
      bannerMessage = `Model Quality Check: Pre-period fit passes (R² = ${ciData.model_quality?.first_diff_r2?.toFixed(3)}), but the 95% CI [${ciData.ci_95[0].toFixed(1)}, ${ciData.ci_95[1].toFixed(1)}] includes 0 — this effect is not distinguishable from noise once model uncertainty is propagated over the post-period.`;
    } else {
      bannerState = 'healthy';
      bannerMessage = `Model Quality Check: Pre-period fit passes (R² = ${ciData.model_quality?.first_diff_r2?.toFixed(3)}), the placebo battery passed, and the effect is significant under the accumulated-error CI.`;
    }
  }

  return (
    <div className="flex flex-col min-h-screen">
      <FetchStatus state={state} error={error} minHeight="min-h-screen">
      <MethodologyHeader
        title="CAUSAL IMPACT — FIRST-DIFF OLS"
        description="First-Differenced OLS constructs a synthetic counterfactual by modelling month-to-month changes (deltas) in the treated signal against a pool of control series. Because first-differencing is immune to cross-term co-normalization artifacts, the approach is used here instead of level-OLS for Google Trends data."
        details={[
          { label: 'Treatment', value: ciData ? `${ciData.treated_series} (launch ${ciData.launch_date})` : 'Launch date loading…' },
          { label: 'Covariates', value: ciData ? ciData.covariates.join(', ') : '—' },
          { label: 'Pre-period months', value: ciData ? String(ciData.n_pre_months) : '—' },
          { label: 'Post-period months', value: ciData ? String(ciData.n_post_months) : '—' },
        ]}
      />

      <div className="flex items-center gap-2 px-6 py-3 border-b border-border bg-surface">
        <span className="text-[10px] font-mono uppercase tracking-wider text-muted-foreground mr-1">View:</span>
        <button
          type="button"
          onClick={() => setView('story')}
          className={`text-[10px] font-mono font-bold uppercase tracking-wider px-3 py-1 border transition-colors cursor-pointer ${
            view === 'story' ? 'text-accent border-accent' : 'text-muted-foreground border-border hover:text-foreground'
          }`}
        >
          Story
        </button>
        <button
          type="button"
          onClick={() => setView('stats')}
          className={`text-[10px] font-mono font-bold uppercase tracking-wider px-3 py-1 border transition-colors cursor-pointer ${
            view === 'stats' ? 'text-accent border-accent' : 'text-muted-foreground border-border hover:text-foreground'
          }`}
        >
          Stats
        </button>
      </div>

      <div className="p-6 border-b border-border bg-surface">
        <VerdictHeadline
          headline={headline}
          confidence={confidence}
          action={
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
          }
        />
      </div>

      <div className="flex flex-col lg:flex-row flex-1">
        <div className={`flex-1 min-w-[600px] ${view === 'stats' ? 'border-r border-border' : ''}`}>
          <Suspense fallback={<ChartFallback />}>
            <CausalImpactCharts data={monthly} />
          </Suspense>
        </div>

        {view === 'stats' && (
        <div className="w-full lg:w-[450px] p-6 bg-surface">
          <h2 className="text-card-label mb-6">POST-PERIOD MONTHLY SUMMARY</h2>

          <div className="space-y-6">
            <Table>
              <TableHeader className="bg-surface-2">
                <TableRow className="hover:bg-transparent border-border">
                  <TableHead className="font-mono text-[10px] h-8">PERIOD</TableHead>
                  <TableHead className="font-mono text-[10px] h-8 text-right">ACTUAL</TableHead>
                  <TableHead className="font-mono text-[10px] h-8 text-right text-accent">EFFECT</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {tableData.map((row) => (
                  <TableRow key={row.period} className="border-border hover:bg-surface-2 transition-colors">
                    <TableCell className="font-mono text-[12px] py-3">{row.period}</TableCell>
                    <TableCell className="font-mono text-[12px] py-3 text-right">{row.actual}</TableCell>
                    <TableCell className="font-mono text-[12px] py-3 text-right font-medium text-accent">{row.effect}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>

            <div className="bg-surface-2 p-5 border border-border flex flex-col gap-4">
              <div className="flex items-center justify-between">
                <span className="text-card-label text-muted-foreground">STATISTICAL SUMMARY</span>
                {ciData && (
                  <span
                    className={`text-[10px] font-mono font-bold tracking-wider px-2 py-0.5 border ${
                      ciData.significant
                        ? 'text-healthy border-healthy'
                        : 'text-critical border-critical'
                    }`}
                  >
                    {ciData.significant ? 'SIGNIFICANT' : 'NOT SIGNIFICANT'}
                  </span>
                )}
              </div>
              <div className="space-y-3">
                <div className="flex justify-between font-mono text-[11px]">
                  <span className="text-muted-foreground">Significant effect detected:</span>
                  <span className={ciData?.significant ? 'text-healthy' : 'text-critical'}>
                    {ciData ? (ciData.significant ? 'YES' : 'NO') : '—'}
                  </span>
                </div>
                <div className="flex justify-between font-mono text-[11px]">
                  <span className="text-muted-foreground">Mean effect (95% CI):</span>
                  <span className="text-foreground">
                    {ciData ? `${ciData.mean_effect.toFixed(2)} [${ciData.ci_95[0].toFixed(1)}, ${ciData.ci_95[1].toFixed(1)}]` : '—'}
                  </span>
                </div>
                <div className="flex justify-between font-mono text-[11px]">
                  <span className="text-muted-foreground">Month-3 durable lift:</span>
                  <span className={ciData?.durable ? 'text-healthy' : 'text-foreground'}>
                    {ciData ? `${ciData.month3_effect.toFixed(2)} pts (${ciData.durable ? 'DURABLE' : 'not durable'})` : '—'}
                  </span>
                </div>
                <div className="flex justify-between font-mono text-[11px]">
                  <span className="text-muted-foreground">Pre-period model fit (R²):</span>
                  <span className={ciData?.model_quality?.r2_pass ? 'text-healthy' : 'text-critical'}>
                    {ciData?.model_quality
                      ? `${ciData.model_quality.first_diff_r2.toFixed(3)} (${ciData.model_quality.r2_pass ? 'PASS' : 'FAIL'})`
                      : '—'}
                  </span>
                </div>
                <div className="flex justify-between font-mono text-[11px]">
                  <span className="text-muted-foreground">Primary model:</span>
                  <span className="text-foreground text-right">
                    {ciData
                      ? primaryModel === 'naive_baseline'
                        ? `NAIVE BASELINE (covariates not jointly significant, p=${fPValue?.toFixed(3) ?? '—'})`
                        : 'COVARIATE-ADJUSTED'
                      : '—'}
                  </span>
                </div>
                {ciData && primaryModel === 'naive_baseline' && covAdj && (
                  <div className="flex justify-between font-mono text-[10px] text-muted-foreground">
                    <span>Reference (covariate model):</span>
                    <span className="text-right">
                      {`${covAdj.mean_effect.toFixed(2)} [${covAdj.ci_95[0].toFixed(1)}, ${covAdj.ci_95[1].toFixed(1)}], not used as primary`}
                    </span>
                  </div>
                )}
                <div className="flex justify-between font-mono text-[11px]">
                  <span className="text-muted-foreground">Placebo battery:</span>
                  <span className={placeboPass ? 'text-healthy' : 'text-critical'}>
                    {ciData ? (placeboPass ? 'PASS' : 'FAIL') : '—'}
                  </span>
                </div>
                {placeboTests.map((t) => (
                  <div key={`${t.series}-${t.against}`} className="flex justify-between font-mono text-[10px] pl-3">
                    <span className="text-muted-foreground">{t.series} vs {t.against}:</span>
                    <span className={t.pass ? 'text-healthy' : 'text-critical'}>
                      {`${t.mean_effect > 0 ? '+' : ''}${t.mean_effect.toFixed(2)} (${t.pass ? 'PASS' : 'FAIL'})`}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            <p className="text-[12px] text-muted-foreground font-sans italic leading-relaxed">
              Note: First-differenced OLS models month-to-month deltas. The counterfactual is
              reconstructed as last_pre_level + cumsum(predicted_deltas), making it immune to
              Google Trends cross-term rescaling artifacts. The 95% CI comes from a 5,000-draw
              simulation that propagates pre-period residual uncertainty through the accumulated
              counterfactual, so it widens over the post-period instead of understating it.
            </p>
          </div>
        </div>
        )}
      </div>

      <div className="bg-surface p-4 border-t border-border">
        <RobustnessVerdict state={bannerState} message={bannerMessage} />
      </div>
      </FetchStatus>
    </div>
  );
}
