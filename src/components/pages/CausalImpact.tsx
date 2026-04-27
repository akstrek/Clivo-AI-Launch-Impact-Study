import MethodologyHeader from '@/components/cards/MethodologyHeader';
import CausalImpactCharts from '@/components/charts/CausalImpactCharts';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

export default function CausalImpact() {
  const tableData = [
    { period: 'Week 1', actual: '142.5', predicted: '122.1', effect: '+20.4', ci: '[18.5, 22.3]', p: '0.001' },
    { period: 'Week 4', actual: '158.2', predicted: '128.4', effect: '+29.8', ci: '[25.2, 34.4]', p: '0.001' },
    { period: 'Week 12', actual: '182.4', predicted: '142.0', effect: '+40.4', ci: '[32.1, 48.7]', p: '0.002' },
    { period: 'Total Period', actual: '1,240k', predicted: '1,020k', effect: '+220k', ci: '[180k, 260k]', p: '0.001' },
  ];

  return (
    <div className="flex flex-col min-h-screen">
      <MethodologyHeader 
        title="BSTS CAUSAL IMPACT" 
        description="Using Bayesian Structural Time Series (BSTS) to construct a synthetic counterfactual. This method models the relationship between the treated signal and a pool of donor (control) signals in the pre-launch phase to project what would have happened without the intervention."
        details={[
          { label: 'Treatment', value: 'GPT-5 Launch (August 2025)' },
          { label: 'Signal', value: 'Google Trends (Topic: AI)' },
          { label: 'Control Pool', value: '8 Related Products' },
          { label: 'Method', value: 'R-CausalImpact / BSTS' },
        ]}
      />

      <div className="flex flex-col lg:flex-row flex-1">
        <div className="flex-1 min-w-[600px] border-r border-border">
          <CausalImpactCharts />
        </div>
        
        <div className="w-full lg:w-[450px] p-6 bg-surface">
          <h2 className="text-card-label mb-6">POST-PERIOD CUMULATIVE SUMMARY</h2>
          
          <div className="space-y-6">
            <Table>
              <TableHeader className="bg-surface-2">
                <TableRow className="hover:bg-transparent border-border">
                  <TableHead className="font-mono text-[10px] h-8">PERIOD</TableHead>
                  <TableHead className="font-mono text-[10px] h-8 text-right">ACTUAL</TableHead>
                  <TableHead className="font-mono text-[10px] h-8 text-right text-accent">EFFECT</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {tableData.map((row) => (
                  <TableRow key={row.period} className="border-border hover:bg-surface-2 transition-colors">
                    <TableCell className="font-mono text-[12px] py-3">{row.period}</TableCell>
                    <TableCell className="font-mono text-[12px] py-3 text-right">{row.actual}</TableCell>
                    <TableCell className="font-mono text-[12px] py-3 text-right font-medium text-accent">
                      {row.effect}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>

            <div className="bg-surface-2 p-5 border border-border flex flex-col gap-4">
              <span className="text-card-label text-muted">STATISTICAL SUMMARY</span>
              <div className="space-y-3">
                <div className="flex justify-between font-mono text-[11px]">
                  <span className="text-muted">Posterior probability of a causal effect:</span>
                  <span className="text-healthy">99.9%</span>
                </div>
                <div className="flex justify-between font-mono text-[11px]">
                  <span className="text-muted">Relative effect (95% CI):</span>
                  <span className="text-foreground">+18.4% [16.2%, 20.8%]</span>
                </div>
                <div className="flex justify-between font-mono text-[11px]">
                  <span className="text-muted">Standard p-value (tail-area):</span>
                  <span className="text-healthy">0.0013</span>
                </div>
              </div>
            </div>
            
            <p className="text-[12px] text-muted-foreground font-sans italic leading-relaxed">
              Note: Probabilities are calculated using 1000 MCMC iterations. The model converged with R-hat &lt; 1.01 for all parameters.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
