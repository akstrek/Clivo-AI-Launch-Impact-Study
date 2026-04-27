import { useState } from 'react';
import { 
  LineChart, 
  Line, 
  XAxis, 
  YAxis, 
  CartesianGrid, 
  Tooltip, 
  ResponsiveContainer, 
  ReferenceLine 
} from 'recharts';
import { 
  Select, 
  SelectContent, 
  SelectItem, 
  SelectTrigger, 
  SelectValue 
} from '@/components/ui/select';

const mockData = Array.from({ length: 100 }, (_, i) => ({
  date: `2025-01-${(i % 31) + 1}`,
  value: 100 + Math.sin(i * 0.1) * 20 + Math.random() * 10,
  isLaunch: i === 45,
  launchLabel: i === 45 ? 'Claude 4.0' : undefined
}));

const SignalExplorer = () => {
  const [timeRange, setTimeRange] = useState('3M');

  return (
    <div className="bg-surface border border-border p-5 flex flex-col gap-6 w-full h-[450px]">
      <div className="flex justify-between items-center bg-surface">
        <h2 className="text-card-label">Signal Explorer</h2>
        <div className="flex gap-3">
          <Select defaultValue="gpt-5">
            <SelectTrigger className="w-40 h-8 text-[12px] bg-surface-2 border-border font-sans">
              <SelectValue placeholder="Product" />
            </SelectTrigger>
            <SelectContent className="bg-surface-2 border-border text-foreground">
              <SelectItem value="gpt-5">GPT-5 Launch</SelectItem>
              <SelectItem value="claude-4">Claude 4.0 Opus</SelectItem>
              <SelectItem value="gemini-3">Gemini 3 Pro</SelectItem>
            </SelectContent>
          </Select>

          <Select defaultValue="github">
            <SelectTrigger className="w-40 h-8 text-[12px] bg-surface-2 border-border font-sans">
              <SelectValue placeholder="Signal" />
            </SelectTrigger>
            <SelectContent className="bg-surface-2 border-border text-foreground">
              <SelectItem value="github">GitHub Stars</SelectItem>
              <SelectItem value="trends">Google Trends</SelectItem>
              <SelectItem value="hn">HN Mention Index</SelectItem>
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
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={mockData} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
            <CartesianGrid vertical={false} />
            <XAxis 
              dataKey="date" 
              axisLine={false} 
              tickLine={false} 
              interval={15}
            />
            <YAxis 
              axisLine={false} 
              tickLine={false} 
              domain={['auto', 'auto']}
            />
            <Tooltip 
              contentStyle={{ 
                backgroundColor: '#1C1C1C', 
                border: '1px solid #3A3A3A',
                borderRadius: '0px',
                padding: '8px 12px'
              }}
              itemStyle={{ 
                fontFamily: 'var(--font-mono)', 
                fontSize: '11px',
                color: '#E5FF00'
              }}
              labelStyle={{
                fontFamily: 'var(--font-mono)',
                fontSize: '10px',
                color: '#737373',
                marginBottom: '4px',
                textTransform: 'uppercase'
              }}
            />
            <ReferenceLine 
              x="2025-01-15" 
              stroke="#FF3B3B" 
              strokeDasharray="3 3" 
              label={{ 
                value: 'LAUNCH EVENT', 
                position: 'top', 
                fill: '#FF3B3B', 
                fontFamily: 'var(--font-mono)', 
                fontSize: 10 
              }} 
            />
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
      </div>
    </div>
  );
};

export default SignalExplorer;
