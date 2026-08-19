import { useState, useEffect } from 'react';
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
} from 'recharts';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { fetchSignal } from '@/lib/api';
import { SignalDataPoint } from '@/types';

const PRODUCTS = [
  { value: 'gpt-5',        label: 'GPT-5 Launch',          signal: 'hn',      signalLabel: 'HN Mention Index', valueKey: 'post_count' },
  { value: 'anthropic-sdk',label: 'Claude Opus 4 (SDK)',    signal: 'github',  signalLabel: 'GitHub Forks',     valueKey: 'forks_added' },
  { value: 'gemini',       label: 'Gemini 3 Pro',           signal: 'hn',      signalLabel: 'HN Mention Index', valueKey: 'post_count' },
  { value: 'chatgpt',      label: 'ChatGPT (Trends)',       signal: 'trends',  signalLabel: 'Google Trends',    valueKey: 'interest' },
  { value: 'claude',       label: 'Claude (HN)',            signal: 'hn',      signalLabel: 'HN Mention Index', valueKey: 'post_count' },
  { value: 'gemini-ai',    label: 'Gemini AI (Trends)',     signal: 'trends',  signalLabel: 'Google Trends',    valueKey: 'interest' },
];

function filterByRange(data: SignalDataPoint[], range: string): SignalDataPoint[] {
  if (!data.length || range === 'ALL') return data;
  const last = new Date(data[data.length - 1].date);
  const months = ({ '1M': 1, '3M': 3, '6M': 6, '1Y': 12 } as any)[range] ?? 999;
  const cutoff = new Date(last);
  cutoff.setMonth(cutoff.getMonth() - months);
  return data.filter(d => new Date(d.date) >= cutoff);
}

const SignalExplorer = () => {
  const [productKey, setProductKey] = useState('gpt-5');
  const [timeRange, setTimeRange] = useState('ALL');
  const [series, setSeries] = useState<SignalDataPoint[]>([]);
  const [launchX, setLaunchX] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const cfg = PRODUCTS.find(p => p.value === productKey)!;

  useEffect(() => {
    setLoading(true);
    setSeries([]);
    setLaunchX(null);
    fetchSignal(cfg.value, cfg.signal)
      .then((data: any) => {
        const rows: SignalDataPoint[] = data.series.map((r: any) => ({
          date: r.week,
          value: r[cfg.valueKey],
          event: r.event,
        }));
        setSeries(rows);
        const launchRow = rows.find((r) => r.event === 'launch_week' || r.event === 'launch_month');
        setLaunchX(launchRow?.date ?? null);
      })
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [productKey]);

  const chartData = filterByRange(series, timeRange);
  const tickInterval = Math.max(1, Math.floor(chartData.length / 7));

  return (
    <div className="bg-surface border border-border p-5 flex flex-col gap-6 w-full h-[450px]">
      <div className="flex justify-between items-center bg-surface">
        <h2 className="text-card-label">Signal Explorer</h2>
        <div className="flex gap-3">
          <Select value={productKey} onValueChange={setProductKey}>
            <SelectTrigger className="w-40 h-8 text-[12px] bg-surface-2 border-border font-sans">
              <SelectValue placeholder="Product" />
            </SelectTrigger>
            <SelectContent className="bg-surface-2 border-border text-foreground">
              {PRODUCTS.map(p => (
                <SelectItem key={p.value} value={p.value}>{p.label}</SelectItem>
              ))}
            </SelectContent>
          </Select>

          <Select value={cfg.signal}>
            <SelectTrigger className="w-40 h-8 text-[12px] bg-surface-2 border-border font-sans">
              <SelectValue>{cfg.signalLabel}</SelectValue>
            </SelectTrigger>
            <SelectContent className="bg-surface-2 border-border text-foreground">
              <SelectItem value={cfg.signal}>{cfg.signalLabel}</SelectItem>
            </SelectContent>
          </Select>

          <div className="flex bg-surface-2 border border-border p-0.5 rounded-[4px]">
            {['1M', '3M', '6M', '1Y', 'ALL'].map((r) => (
              <button
                key={r}
                onClick={() => setTimeRange(r)}
                className={`px-3 py-1 text-[10px] font-mono font-medium transition-colors ${
                  timeRange === r ? 'bg-accent text-background' : 'text-muted-foreground hover:text-foreground'
                }`}
              >
                {r}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="flex-1 w-full relative">
        {loading ? (
          <div className="flex items-center justify-center h-full text-muted-foreground text-[11px] font-mono tracking-widest">
            LOADING…
          </div>
        ) : (
          <ResponsiveContainer width="100%" height="100%" initialDimension={{ width: 800, height: 300 }}>
            <LineChart data={chartData} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
              <CartesianGrid vertical={false} />
              <XAxis
                dataKey="date"
                axisLine={false}
                tickLine={false}
                interval={tickInterval}
                tick={{ fontSize: 9, fill: '#737373', fontFamily: 'var(--font-mono)' }}
              />
              <YAxis
                axisLine={false}
                tickLine={false}
                domain={['auto', 'auto']}
                tick={{ fontSize: 9, fill: '#737373', fontFamily: 'var(--font-mono)' }}
              />
              <Tooltip
                contentStyle={{ backgroundColor: '#1C1C1C', border: '1px solid #3A3A3A', borderRadius: '0px', padding: '8px 12px' }}
                itemStyle={{ fontFamily: 'var(--font-mono)', fontSize: '11px', color: '#E5FF00' }}
                labelStyle={{ fontFamily: 'var(--font-mono)', fontSize: '10px', color: '#737373', marginBottom: '4px', textTransform: 'uppercase' }}
              />
              {launchX && (
                <ReferenceLine
                  x={launchX}
                  stroke="#FF3B3B"
                  strokeDasharray="3 3"
                  label={{ value: 'LAUNCH EVENT', position: 'top', fill: '#FF3B3B', fontFamily: 'var(--font-mono)', fontSize: 10 }}
                />
              )}
              <Line
                type="monotone"
                dataKey="value"
                stroke="#E5FF00"
                strokeWidth={2}
                dot={false}
                activeDot={{ r: 4, strokeWidth: 0, fill: '#E5FF00' }}
                animationDuration={600}
              />
            </LineChart>
          </ResponsiveContainer>
        )}
      </div>
    </div>
  );
};

export default SignalExplorer;
