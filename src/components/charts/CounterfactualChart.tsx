import { 
  LineChart, 
  Line, 
  XAxis, 
  YAxis, 
  CartesianGrid, 
  Tooltip, 
  ResponsiveContainer, 
  ReferenceArea
} from 'recharts';

const mockData = Array.from({ length: 40 }, (_, i) => {
  const isPost = i >= 20;
  // Gap increases over time
  const gap = isPost ? (i - 20) * 1.5 : Math.random() * 2;
  const actual = 120 + i * 1.5 + gap;
  const synthetic = 120 + i * 1.5;
  return {
    week: i - 20,
    actual,
    synthetic,
    gap: actual - synthetic
  };
});

const CounterfactualChart = () => {
  return (
    <div className="w-full h-full p-6 flex flex-col gap-4">
      <div className="flex justify-between items-center bg-surface">
        <h2 className="text-card-label">Actual vs Synthetic Counterfactual</h2>
        <div className="flex gap-4">
          <div className="flex items-center gap-2">
            <div className="w-3 h-[2px] bg-accent" />
            <span className="text-[10px] font-mono text-muted uppercase">Actual</span>
          </div>
          <div className="flex items-center gap-2">
            <div className="w-3 h-[2px] bg-muted border-t border-dashed" />
            <span className="text-[10px] font-mono text-muted uppercase">Synthetic</span>
          </div>
        </div>
      </div>

      <div className="flex-1 min-h-[300px]">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={mockData} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
            <CartesianGrid vertical={false} />
            <XAxis dataKey="week" tick={{ fontSize: 10, fill: '#737373', fontFamily: 'var(--font-mono)' }} />
            <YAxis tick={{ fontSize: 10, fill: '#737373', fontFamily: 'var(--font-mono)' }} />
            <Tooltip 
              contentStyle={{ backgroundColor: '#1C1C1C', border: '1px solid #3A3A3A', borderRadius: '0px' }}
              itemStyle={{ fontFamily: 'var(--font-mono)', fontSize: '11px' }}
            />
            
            {/* Treatment Marker */}
            {/* @ts-ignore - ReferenceArea props type mismatch in recharts */}
            <ReferenceArea 
              {...({ 
                x1: 0, 
                x2: 20, 
                fill: "#E5FF00", 
                fillOpacity: 0.03, 
                label: { 
                  value: 'POST-TREATMENT', 
                  position: 'top' as any, 
                  fill: '#E5FF00', 
                  fontSize: 10, 
                  fontFamily: 'var(--font-mono)', 
                  offset: 10 
                } 
              } as any)} 
            />
            
            <Line type="monotone" dataKey="actual" stroke="#E5FF00" strokeWidth={2} dot={false} animationDuration={800} />
            <Line type="monotone" dataKey="synthetic" stroke="#737373" strokeWidth={1} strokeDasharray="5 5" dot={false} animationDuration={800} />
          </LineChart>
        </ResponsiveContainer>
      </div>

      <div className="grid grid-cols-3 gap-1 border-t border-border mt-4">
        {[
          { label: 'Week 1 Effect', value: '+1.5%', sub: 'p=0.21' },
          { label: 'Week 4 Effect', value: '+6.2%', sub: 'p=0.04' },
          { label: 'Week 12 Effect', value: '+14.8%', sub: 'p=0.002' },
        ].map((m) => (
          <div key={m.label} className="bg-surface-2 p-4 flex flex-col gap-1 border-r border-border last:border-r-0">
            <span className="text-[10px] uppercase text-muted font-mono tracking-wider">{m.label}</span>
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
