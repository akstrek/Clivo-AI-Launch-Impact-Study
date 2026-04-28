import {
  LineChart,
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
}

interface Props {
  data?: MonthlyRow[];
}

const MOCK_DATA = Array.from({ length: 40 }, (_, i) => {
  const isPost = i >= 20;
  const actual = 100 + i * 1.2 + (isPost ? 20 + Math.random() * 5 : Math.random() * 5);
  const predicted = 100 + i * 1.2 + Math.random() * 5;
  return { time: i - 20, actual, predicted, effect: isPost ? actual - predicted : 0, cumulative: isPost ? (actual - predicted) * (i - 19) : 0 };
});

const CausalImpactCharts = ({ data }: Props) => {
  let chartData: any[];

  if (data && data.length > 0) {
    let cumulative = 0;
    chartData = data.map((m, i) => {
      cumulative += m.effect;
      return {
        time: i + 1,
        actual: m.actual,
        predicted: m.counterfactual,
        effect: m.effect,
        cumulative,
        label: m.month.slice(0, 7),
      };
    });
  } else {
    chartData = MOCK_DATA;
  }

  return (
    <div className="flex flex-col w-full h-[720px] bg-background">
      {/* 1. Observed vs Predicted */}
      <div className="flex-1 border-b border-border p-4">
        <span className="text-card-label">Observed vs Counterfactual</span>
        <ResponsiveContainer width="100%" height="90%">
          <LineChart data={chartData}>
            <CartesianGrid vertical={false} />
            <XAxis dataKey={data ? 'label' : 'time'} hide />
            <YAxis tick={{ fontSize: 10, fill: '#737373', fontFamily: 'var(--font-mono)' }} />
            <Tooltip contentStyle={{ backgroundColor: '#1C1C1C', border: '1px solid #3A3A3A', borderRadius: '0' }} />
            <Line type="monotone" dataKey="actual" name="Actual" stroke="#E5FF00" dot={false} strokeWidth={2} />
            <Line type="monotone" dataKey="predicted" name="Counterfactual" stroke="#737373" strokeDasharray="5 5" dot={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>

      {/* 2. Pointwise Effect */}
      <div className="flex-1 border-b border-border p-4">
        <span className="text-card-label">Pointwise Effect (Residuals)</span>
        <ResponsiveContainer width="100%" height="90%">
          <AreaChart data={chartData}>
            <CartesianGrid vertical={false} />
            <XAxis dataKey={data ? 'label' : 'time'} hide />
            <YAxis tick={{ fontSize: 10, fill: '#737373', fontFamily: 'var(--font-mono)' }} />
            <Area type="step" dataKey="effect" fill="#E5FF00" stroke="#E5FF00" fillOpacity={0.1} />
          </AreaChart>
        </ResponsiveContainer>
      </div>

      {/* 3. Cumulative Effect */}
      <div className="flex-1 p-4">
        <span className="text-card-label">Cumulative Effect</span>
        <ResponsiveContainer width="100%" height="90%">
          <LineChart data={chartData}>
            <CartesianGrid vertical={false} />
            <XAxis dataKey={data ? 'label' : 'time'} tick={{ fontSize: 10, fill: '#737373', fontFamily: 'var(--font-mono)' }} />
            <YAxis tick={{ fontSize: 10, fill: '#737373', fontFamily: 'var(--font-mono)' }} />
            <Line type="monotone" dataKey="cumulative" stroke="#E5FF00" dot={false} strokeWidth={2} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
};

export default CausalImpactCharts;
