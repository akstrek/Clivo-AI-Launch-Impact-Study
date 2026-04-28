import React from 'react';
import { AnalysisSummary } from '@/types';
import { Card } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Link } from 'react-router-dom';

interface ResultCardProps {
  summary: AnalysisSummary;
}

const ResultCard: React.FC<ResultCardProps> = ({ summary }) => {
  const statusColor = {
    significant: 'bg-healthy text-background',
    'not-significant': 'bg-muted text-muted-foreground',
    pending: 'bg-warning text-background',
  };

  const path = ({
    'DIFFERENCE-IN-DIFFERENCES': '/did',
    'CAUSAL IMPACT': '/causal-impact',
    'SYNTHETIC CONTROL': '/synthetic-control',
    'DID': '/did',
    'CAUSALIMPACT (FIRST-DIFF OLS)': '/causal-impact',
  } as Record<string, string>)[summary.method.toUpperCase()] || '/';

  return (
    <Card className="bg-surface border-border p-5 rounded-none flex flex-col gap-4 flex-1">
      <div className="flex justify-between items-center">
        <span className="text-card-label">{summary.method}</span>
        <Badge className={`rounded-none font-mono text-[10px] px-1.5 py-0 border-none ${statusColor[summary.status]}`}>
          {summary.status.replace('-', ' ').toUpperCase()}
        </Badge>
      </div>

      <div>
        <div className="text-[32px] font-bold font-mono text-foreground leading-tight">
          {summary.effectEstimate}
        </div>
        <div className="grid grid-cols-2 gap-4 mt-4 font-mono text-[11px]">
          <div className="flex flex-col">
            <span className="text-muted text-[10px] uppercase">95% Confidence</span>
            <span className="text-foreground">{summary.ci}</span>
          </div>
          <div className="flex flex-col">
            <span className="text-muted text-[10px] uppercase">P-Value</span>
            <span className={`font-bold ${summary.status === 'significant' ? 'text-healthy' : 'text-foreground'}`}>
              {summary.pValue}
            </span>
          </div>
          <div className="flex flex-col">
            <span className="text-muted text-[10px] uppercase">Sample Size</span>
            <span className="text-foreground">{summary.sampleSize.toLocaleString()}</span>
          </div>
        </div>
      </div>

      <div className="mt-auto pt-4 border-t border-border">
        <Link to={path} className="text-[12px] font-medium text-accent hover:underline flex items-center gap-1 group">
          View full analysis 
          <span className="group-hover:translate-x-1 transition-transform">→</span>
        </Link>
      </div>
    </Card>
  );
};

export default ResultCard;
