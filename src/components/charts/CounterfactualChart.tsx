import {
  ComposedChart,
  Line,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  ReferenceArea,
} from 'recharts';

interface WeekRow { week: string | number; actual: number; synthetic: number; gap: number; }
interface MilestoneRow { label: string; value: string; sub: string; }

interface Props {
  data: WeekRow[];
  milestones: MilestoneRow[];
}

const CounterfactualChart = ({ data, milestones }: Props) => {
  // `gapBase`/`gapSpan` stack into a band that fills the space between the actual and
  // synthetic lines regardless of which one is on top for a given week (the gap flips sign
  // in the later weeks of this series).
  const chartData = data.map((d) => ({
    ...d,
    gapBase: Math.min(d.actual, d.synthetic),
    gapSpan: Math.abs(d.actual - d.synthetic),
  }));
  const tiles = milestones;

  const firstWeek = chartData[0]?.week;
  const lastWeek = chartData[chartData.length - 1]?.week;

  // Only surface actual/synthetic in the tooltip — the gapBase/gapSpan series exist purely
  // to render the shaded band and would otherwise show up as extra, confusing rows.
  const renderTooltip = ({ active, payload, label }: any) => {
    if (!active || !payload?.length) return null;
    const rows = payload.filter((p: any) => p.dataKey === 'actual' || p.dataKey === 'synthetic');
    if (!rows.length) return null;
    return (
      <div style={{ backgroundColor: '#1C1C1C', border: '1px solid #3A3A3A' }} className="px-3 py-2">
        <div className="text-[10px] font-mono text-muted-foreground mb-1">{label}</div>
        {rows.map((r: any) => (
          <div key={r.dataKey} className="text-[11px] font-mono" style={{ color: r.color }}>
            {r.dataKey === 'actual' ? 'Actual' : 'Synthetic'}: {r.value}
          </div>
        ))}
      </div>
    );
  };

  return (
    <div className="w-full h-full p-6 flex flex-col gap-4">
      <div className="flex justify-between items-center bg-surface">
        <h2 className="text-card-label">Actual vs Synthetic Counterfactual</h2>
        <div className="flex gap-4">
          <div className="flex items-center gap-2">
            <div className="w-3 h-[2px] bg-accent" />
            <span className="text-[10px] font-mono text-muted-foreground uppercase">Actual</span>
          </div>
          <div className="flex items-center gap-2">
            <div className="w-3 h-[2px] bg-muted border-t border-dashed" />
            <span className="text-[10px] font-mono text-muted-foreground uppercase">Synthetic</span>
          </div>
          <div className="flex items-center gap-2">
            <div className="w-3 h-3 bg-accent/15 border border-accent/30" />
            <span className="text-[10px] font-mono text-muted-foreground uppercase">Gap</span>
          </div>
        </div>
      </div>

      <p className="text-[10px] font-mono text-muted-foreground italic -mt-1">
        Shaded band = gap vs. synthetic control (what activity would have looked like without the launch)
      </p>

      <div className="flex-1 min-h-[300px]">
        <ResponsiveContainer width="100%" height="100%" initialDimension={{ width: 600, height: 300 }}>
          <ComposedChart data={chartData} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
            <CartesianGrid vertical={false} />
            <XAxis dataKey="week" tick={{ fontSize: 10, fill: '#737373', fontFamily: 'var(--font-mono)' }} />
            <YAxis tick={{ fontSize: 10, fill: '#737373', fontFamily: 'var(--font-mono)' }} />
            <Tooltip content={renderTooltip} />

            {/* @ts-ignore */}
            <ReferenceArea
              {...({
                x1: firstWeek,
                x2: lastWeek,
                fill: '#E5FF00',
                fillOpacity: 0.03,
                label: {
                  value: 'POST-TREATMENT',
                  position: 'top' as any,
                  fill: '#E5FF00',
                  fontSize: 10,
                  fontFamily: 'var(--font-mono)',
                  offset: 10,
                },
              } as any)}
            />

            {/* Invisible base stacks the visible span on top of it, forming a band between
                the actual/synthetic lines rather than a fill down to the axis. */}
            <Area type="monotone" dataKey="gapBase" stackId="gap" stroke="none" fill="transparent" isAnimationActive={false} legendType="none" tooltipType="none" />
            <Area type="monotone" dataKey="gapSpan" stackId="gap" stroke="none" fill="#E5FF00" fillOpacity={0.12} isAnimationActive={false} legendType="none" tooltipType="none" />

            <Line type="monotone" dataKey="actual" stroke="#E5FF00" strokeWidth={2} dot={false} animationDuration={800} />
            <Line type="monotone" dataKey="synthetic" stroke="#737373" strokeWidth={1} strokeDasharray="5 5" dot={false} animationDuration={800} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      <div className="grid grid-cols-3 gap-1 border-t border-border mt-4">
        {tiles.map((m) => (
          <div key={m.label} className="bg-surface-2 p-4 flex flex-col gap-1 border-r border-border last:border-r-0">
            <span className="text-[10px] uppercase text-muted-foreground font-mono tracking-wider">{m.label}</span>
            <div className="flex items-baseline gap-2">
              <span className="text-[18px] font-bold font-mono text-accent">{m.value}</span>
              <span className="text-[10px] font-mono text-muted-2">{m.sub}</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

export default CounterfactualChart;
