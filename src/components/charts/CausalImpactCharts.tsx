import {
  LineChart,
  ComposedChart,
  Line,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';

interface MonthlyRow {
  month: string;
  actual: number;
  counterfactual: number;
  effect: number;
  // Pointwise 95% accumulated-error band on `effect`, from the same
  // simulation as the reported CI. Optional -- older cached JSON (or a
  // backend running a pre-honesty-fix version) won't have these keys.
  band_lo?: number;
  band_hi?: number;
}

interface Props {
  data: MonthlyRow[];
}

const CausalImpactCharts = ({ data }: Props) => {
  let cumulative = 0;
  const chartData = data.map((m, i) => {
    cumulative += m.effect;
    const hasBand = m.band_lo !== undefined && m.band_hi !== undefined;
    return {
      time: i + 1,
      actual: m.actual,
      predicted: m.counterfactual,
      effect: m.effect,
      cumulative,
      label: m.month.slice(0, 7),
      band: hasBand ? [m.band_lo, m.band_hi] : undefined,
      // Range band between actual and counterfactual, for the shaded
      // "what-if" gap fill in the Observed vs Counterfactual chart.
      gap: [Math.min(m.actual, m.counterfactual), Math.max(m.actual, m.counterfactual)] as [number, number],
    };
  });

  const hasEffectBand = chartData.some((d) => Array.isArray(d.band));

  return (
    <div className="flex flex-col w-full h-[720px] bg-background">
      {/* 1. Observed vs Predicted */}
      <div className="flex-1 border-b border-border p-4 relative">
        <span className="text-card-label">Observed vs Counterfactual</span>
        <span className="hidden sm:block absolute top-4 right-4 z-10 max-w-[220px] text-right text-[10px] font-mono text-muted-foreground/70 italic pointer-events-none leading-snug">
          shaded: gap vs. what would have happened without the launch
        </span>
        <ResponsiveContainer width="100%" height="90%" initialDimension={{ width: 600, height: 200 }}>
          <ComposedChart data={chartData}>
            <CartesianGrid vertical={false} />
            <XAxis dataKey="label" hide />
            <YAxis tick={{ fontSize: 10, fill: '#737373', fontFamily: 'var(--font-mono)' }} />
            <Tooltip contentStyle={{ backgroundColor: '#1C1C1C', border: '1px solid #3A3A3A', borderRadius: '0' }} />
            <Area
              type="monotone"
              dataKey="gap"
              name="Gap"
              stroke="none"
              fill="#E5FF00"
              fillOpacity={0.1}
              isAnimationActive={false}
              legendType="none"
              tooltipType="none"
            />
            <Line type="monotone" dataKey="actual" name="Actual" stroke="#E5FF00" dot={false} strokeWidth={2} />
            <Line type="monotone" dataKey="predicted" name="Counterfactual" stroke="#737373" strokeDasharray="5 5" dot={false} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      {/* 2. Pointwise Effect */}
      <div className="flex-1 border-b border-border p-4">
        <span className="text-card-label">Pointwise Effect (Residuals)</span>
        <ResponsiveContainer width="100%" height="90%" initialDimension={{ width: 600, height: 200 }}>
          <AreaChart data={chartData}>
            <CartesianGrid vertical={false} />
            <XAxis dataKey="label" hide />
            <YAxis tick={{ fontSize: 10, fill: '#737373', fontFamily: 'var(--font-mono)' }} />
            {hasEffectBand && (
              <Area
                type="monotone"
                dataKey="band"
                name="95% band"
                stroke="none"
                fill="#737373"
                fillOpacity={0.18}
                isAnimationActive={false}
              />
            )}
            <Area type="step" dataKey="effect" fill="#E5FF00" stroke="#E5FF00" fillOpacity={0.1} />
          </AreaChart>
        </ResponsiveContainer>
      </div>

      {/* 3. Cumulative Effect */}
      <div className="flex-1 p-4">
        <span className="text-card-label">Cumulative Effect</span>
        <ResponsiveContainer width="100%" height="90%" initialDimension={{ width: 600, height: 200 }}>
          <LineChart data={chartData}>
            <CartesianGrid vertical={false} />
            <XAxis dataKey="label" tick={{ fontSize: 10, fill: '#737373', fontFamily: 'var(--font-mono)' }} />
            <YAxis tick={{ fontSize: 10, fill: '#737373', fontFamily: 'var(--font-mono)' }} />
            <Line type="monotone" dataKey="cumulative" stroke="#E5FF00" dot={false} strokeWidth={2} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
};

export default CausalImpactCharts;
