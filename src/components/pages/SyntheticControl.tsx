import MethodologyHeader from '@/components/cards/MethodologyHeader';
import CounterfactualChart from '@/components/charts/CounterfactualChart';
import DonorWeightsChart from '@/components/charts/DonorWeightsChart';

export default function SyntheticControl() {
  return (
    <div className="flex flex-col min-h-screen">
      <MethodologyHeader 
        title="SYNTHETIC CONTROL METHOD" 
        description="Applied when a direct control group is unavailable. SCM creates a weighted combination of control products (the donor pool) that mimics the treated unit's behavior before the launch. This synthetic unit provides the counterfactual estimate."
        details={[
          { label: 'Treatment', value: 'Gemini 3 Pro Launch (Nov 2025)' },
          { label: 'Signal', value: 'HN Activity Score' },
          { label: 'Donor Pool Size', value: '42 Products' },
          { label: 'MSE Ratio', value: '0.0024 (Excellent fit)' },
        ]}
      />

      <div className="flex flex-col xl:flex-row flex-1">
        <div className="flex-1 border-r border-border min-h-[500px]">
          <CounterfactualChart />
        </div>
        
        <div className="w-full xl:w-96 bg-surface border-l border-border flex flex-col">
          <div className="h-64 border-b border-border">
            <DonorWeightsChart />
          </div>
          
          <div className="p-6 flex-1 bg-surface-2">
            <h3 className="text-card-label mb-4">Donor Insights</h3>
            <div className="space-y-4">
              {[
                { name: 'Model A', weight: '42.0%', note: 'Primary correlated trend' },
                { name: 'Predictor X', weight: '28.0%', note: 'Stable baseline contributor' },
                { name: 'Control 12', weight: '15.0%', note: 'Matches seasonal volatility' },
              ].map((donor) => (
                <div key={donor.name} className="flex flex-col border-l-2 border-border pl-3 py-1 gap-1">
                  <div className="flex justify-between items-baseline">
                    <span className="text-[13px] font-medium text-foreground">{donor.name}</span>
                    <span className="text-[12px] font-mono text-accent">{donor.weight}</span>
                  </div>
                  <span className="text-[11px] text-muted-foreground">{donor.note}</span>
                </div>
              ))}
            </div>

            <div className="mt-8 bg-surface border border-border p-4">
              <span className="text-card-label text-muted block mb-2">VALIDITY CHECK</span>
              <p className="text-[11px] leading-relaxed text-foreground">
                Synthetic control matches pre-treatment path with 98% accuracy. Placebo tests confirm the result is not due to random chance (p = 0.002).
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
