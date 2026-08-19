import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from 'recharts';

interface TrendRow { week: number; treatment: number; control: number | null; }

interface Props {
  data: TrendRow[];
  parallelTrendsPassed: boolean;
  parallelTrendsPValue?: number;
}

const ParallelTrendsChart = ({ data, parallelTrendsPassed, parallelTrendsPValue }: Props) => {
  const chartData = data;
  const passed = parallelTrendsPassed;
  const pLabel = parallelTrendsPValue !== undefined
    ? `Parallel trends test: p = ${parallelTrendsPValue.toFixed(4)} (${passed ? 'PASSED' : 'FAILED'})`
    : 'Parallel trends test: p unavailable';

  return (
    <div className="w-full h-full p-4 flex flex-col gap-4">
      <div className="flex justify-between items-center">
        <span className="text-card-label">Pre-Trends Analysis</span>
        <div className={`text-[11px] font-mono ${passed ? 'text-healthy' : 'text-critical'}`}>
          {pLabel}
        </div>
      </div>

      <div className="flex-1">
        <ResponsiveContainer width="100%" height="100%" initialDimension={{ width: 500, height: 350 }}>
          <LineChart data={chartData} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
            <CartesianGrid vertical={false} />
            <XAxis
              dataKey="week"
              label={{ value: 'Weeks relative to launch', position: 'bottom', offset: -10, fontSize: 10, fill: '#737373', fontFamily: 'var(--font-mono)' }}
              tick={{ fontSize: 10, fill: '#737373', fontFamily: 'var(--font-mono)' }}
            />
            <YAxis tick={{ fontSize: 10, fill: '#737373', fontFamily: 'var(--font-mono)' }} />
            <Tooltip
              contentStyle={{ backgroundColor: '#1C1C1C', border: '1px solid #3A3A3A', borderRadius: '0px' }}
              itemStyle={{ fontFamily: 'var(--font-mono)', fontSize: '11px' }}
            />
            <Legend
              verticalAlign="top"
              align="right"
              iconType="square"
              wrapperStyle={{ fontSize: '10px', fontFamily: 'var(--font-mono)', textTransform: 'uppercase', paddingBottom: '10px' }}
            />
            <Line type="monotone" dataKey="treatment" name="Treatment" stroke="#E5FF00" strokeWidth={2} dot={false} isAnimationActive={true} />
            <Line type="monotone" dataKey="control" name="Control" stroke="#737373" strokeWidth={1.5} dot={false} isAnimationActive={true} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
};

export default ParallelTrendsChart;
