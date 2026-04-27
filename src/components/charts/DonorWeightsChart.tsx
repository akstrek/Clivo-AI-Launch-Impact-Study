import { 
  BarChart, 
  Bar, 
  XAxis, 
  YAxis, 
  CartesianGrid, 
  Tooltip, 
  ResponsiveContainer,
  Cell
} from 'recharts';

const mockWeights = [
  { name: 'Model A', weight: 0.42 },
  { name: 'Predictor X', weight: 0.28 },
  { name: 'Control 12', weight: 0.15 },
  { name: 'Benchmark B', weight: 0.10 },
  { name: 'Others', weight: 0.05 },
].sort((a, b) => b.weight - a.weight);

const DonorWeightsChart = () => {
  return (
    <div className="w-full h-full p-6 flex flex-col gap-4">
      <h2 className="text-card-label">Synthetic Donor Weights</h2>
      
      <div className="flex-1">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart 
            data={mockWeights} 
            layout="vertical" 
            margin={{ top: 0, right: 30, left: 40, bottom: 0 }}
          >
            <CartesianGrid horizontal={false} />
            <XAxis type="number" hide />
            <YAxis 
              dataKey="name" 
              type="category" 
              axisLine={false} 
              tickLine={false} 
              tick={{ fontSize: 10, fill: '#F5F5F5', fontFamily: 'var(--font-mono)' }}
            />
            <Tooltip 
              cursor={{ fill: 'rgba(229, 255, 0, 0.05)' }}
              contentStyle={{ backgroundColor: '#1C1C1C', border: '1px solid #3A3A3A', borderRadius: '0px' }}
              itemStyle={{ fontFamily: 'var(--font-mono)', fontSize: '11px', color: '#E5FF00' }}
            />
            <Bar dataKey="weight" radius={[0, 2, 2, 0]} animationDuration={1000}>
              {mockWeights.map((entry, index) => (
                <Cell key={`cell-${index}`} fill={index === 0 ? '#E5FF00' : '#4A4A4A'} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      
      <div className="text-[11px] text-muted-foreground font-sans mt-2">
        Optimizer: MSCM (Mean Squared Error Minimization). Weights sum to 1.0.
      </div>
    </div>
  );
};

export default DonorWeightsChart;
