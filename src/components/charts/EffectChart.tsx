import { 
  AreaChart, 
  Area, 
  XAxis, 
  YAxis, 
  CartesianGrid, 
  Tooltip, 
  ResponsiveContainer 
} from 'recharts';

const mockData = Array.from({ length: 12 }, (_, i) => {
  const lift = 10 + i * 1.5;
  return {
    week: i + 1,
    lift,
    lower: lift - (3 + i * 0.2),
    upper: lift + (3 + i * 0.2),
  };
});

const EffectChart = () => {
  return (
    <div className="w-full h-full p-4 flex flex-col gap-4">
      <div className="flex justify-between items-center">
        <span className="text-card-label">Post-Launch Treatment Effect</span>
        <div className="text-[11px] font-mono text-muted">
          95% Confidence interval shown
        </div>
      </div>
      
      <div className="flex-1">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={mockData} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
            <CartesianGrid vertical={false} />
            <XAxis 
              dataKey="week" 
              label={{ value: 'Weeks post-launch', position: 'bottom', offset: -10, fontSize: 10, fill: '#737373', fontFamily: 'var(--font-mono)' }}
              tick={{ fontSize: 10, fill: '#737373', fontFamily: 'var(--font-mono)' }}
            />
            <YAxis 
              unit="%" 
              tick={{ fontSize: 10, fill: '#737373', fontFamily: 'var(--font-mono)' }}
            />
            <Tooltip 
              contentStyle={{ backgroundColor: '#1C1C1C', border: '1px solid #3A3A3A', borderRadius: '0px' }}
              itemStyle={{ fontFamily: 'var(--font-mono)', fontSize: '11px' }}
            />
            <Area 
              type="monotone" 
              dataKey="lift" 
              stroke="#E5FF00" 
              fill="#E5FF00" 
              fillOpacity={0.1} 
              strokeWidth={2}
              animationDuration={1000}
            />
            <Area 
              type="monotone" 
              dataKey="upper" 
              stroke="transparent" 
              fill="#E5FF00" 
              fillOpacity={0.05} 
              animationDuration={1000}
            />
            <Area 
              type="monotone" 
              dataKey="lower" 
              stroke="transparent" 
              fill="#E5FF00" 
              fillOpacity={0} 
              animationDuration={1000}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
};

export default EffectChart;
