import React from 'react';
import { HeroMetric } from '@/types';
import { Area, AreaChart, ResponsiveContainer } from 'recharts';

interface HeroMetricCardProps {
  metric: HeroMetric;
  isLast?: boolean;
}

const HeroMetricCard: React.FC<HeroMetricCardProps> = ({ metric, isLast }) => {
  return (
    <div className={`bg-surface p-5 flex flex-col gap-2 min-h-[140px] flex-1 ${!isLast ? 'border-r border-border' : ''}`}>
      <div className="flex justify-between items-start">
        <div className="flex flex-col">
          <span className="text-card-label text-muted-foreground">{metric.label}</span>
          <span className="text-[12px] font-medium text-foreground mt-0.5">{metric.productName}</span>
        </div>
        {metric.sparkline && (
          <div className="w-16 h-8">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={metric.sparkline.map((val, i) => ({ i, val }))}>
                <Area 
                  type="monotone" 
                  dataKey="val" 
                  stroke="var(--color-accent)" 
                  fill="var(--color-accent)" 
                  fillOpacity={0.1} 
                  strokeWidth={1.5}
                  isAnimationActive={false}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      <div className="mt-auto">
        <div className="text-card-metric font-mono text-accent leading-none">
          {metric.effectSize}
        </div>
        <div className="flex flex-col mt-2">
          <span className="text-[11px] font-mono text-foreground">
            95% CI: <span className="text-muted-foreground">{metric.ci}</span>
          </span>
          <span className="text-[10px] font-mono text-muted-foreground uppercase mt-0.5">
            P-VALUE: {metric.pValue}
          </span>
        </div>
      </div>
    </div>
  );
};

export default HeroMetricCard;
