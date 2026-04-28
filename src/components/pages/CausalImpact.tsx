import { useState, useEffect, lazy, Suspense } from 'react';
import MethodologyHeader from '@/components/cards/MethodologyHeader';
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from "@/components/ui/table";
import { fetchCausalImpactResults } from '@/lib/api';

const CausalImpactCharts = lazy(() => import('@/components/charts/CausalImpactCharts'));

const ChartFallback = () => (
  <div className="flex items-center justify-center h-[720px]">
    <span className="text-[11px] font-mono text-muted tracking-widest">LOADING CHARTS…</span>
  </div>
);

export default function CausalImpact() {
  const [ciData, setCiData] = useState<any>(null);

  useEffect(() => {
    fetchCausalImpactResults().then(setCiData).catch(console.error);
  }, []);

  const monthly: any[] = ciData?.monthly ?? [];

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
        { period: 'Month 9', actual: '—', effect: '—' },
        { period: 'Mean Effect', actual: '—', effect: '—' },
      ];

  return (
    <div className="flex flex-col min-h-screen">
      <MethodologyHeader
        title="CAUSAL IMPACT — FIRST-DIFF OLS"
        description="First-Differenced OLS constructs a synthetic counterfactual by modelling month-to-month changes (deltas) in the treated signal against a pool of control series. Because first-differencing is immune to cross-term co-normalization artifacts, the approach is used here instead of level-OLS for Google Trends data."
        details={[
          { label: 'Treatment', value: ciData ? `${ciData.treated_series} (launch ${ciData.launch_date})` : 'GPT-5 Launch (August 2025)' },
          { label: 'Covariates', value: ciData ? ciData.covariates.join(', ') : 'Claude AI, Gemini AI' },
          { label: 'Pre-period months', value: ciData ? String(ciData.n_pre_months) : '31' },
          { label: 'Post-period months', value: ciData ? String(ciData.n_post_months) : '9' },
        ]}
      />

      <div className="flex flex-col lg:flex-row flex-1">
        <div className="flex-1 min-w-[600px] border-r border-border">
          <Suspense fallback={<ChartFallback />}>
            <CausalImpactCharts data={monthly.length > 0 ? monthly : undefined} />
          </Suspense>
        </div>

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
              <span className="text-card-label text-muted">STATISTICAL SUMMARY</span>
              <div className="space-y-3">
                <div className="flex justify-between font-mono text-[11px]">
                  <span className="text-muted">Significant effect detected:</span>
                  <span className={ciData?.significant ? 'text-healthy' : 'text-critical'}>
                    {ciData ? (ciData.significant ? 'YES' : 'NO') : '—'}
                  </span>
                </div>
                <div className="flex justify-between font-mono text-[11px]">
                  <span className="text-muted">Mean effect (95% CI):</span>
                  <span className="text-foreground">
                    {ciData ? `${ciData.mean_effect.toFixed(2)} [${ciData.ci_95[0].toFixed(1)}, ${ciData.ci_95[1].toFixed(1)}]` : '—'}
                  </span>
                </div>
                <div className="flex justify-between font-mono text-[11px]">
                  <span className="text-muted">Month-3 durable lift:</span>
                  <span className={ciData?.durable ? 'text-healthy' : 'text-foreground'}>
                    {ciData ? `${ciData.month3_effect.toFixed(2)} pts (${ciData.durable ? 'DURABLE' : 'not durable'})` : '—'}
                  </span>
                </div>
                <div className="flex justify-between font-mono text-[11px]">
                  <span className="text-muted">Placebo (Claude AI) — significant:</span>
                  <span className={ciData?.placebo?.significant ? 'text-critical' : 'text-healthy'}>
                    {ciData ? (ciData.placebo.significant ? 'YES (FAIL)' : 'NO (PASS)') : '—'}
                  </span>
                </div>
              </div>
            </div>

            <p className="text-[12px] text-muted-foreground font-sans italic leading-relaxed">
              Note: First-differenced OLS models month-to-month deltas. The counterfactual is
              reconstructed as last_pre_level + cumsum(predicted_deltas), making it immune to
              Google Trends cross-term rescaling artifacts.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
