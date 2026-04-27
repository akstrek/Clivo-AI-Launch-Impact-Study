export interface HeroMetric {
  id: string;
  label: string;
  productName: string;
  effectSize: string;
  ci: string;
  pValue: number;
  sparkline?: number[];
  unit?: string;
  halfLife?: string;
}

export interface SignalDataPoint {
  date: string;
  value: number;
  isLaunch?: boolean;
  launchLabel?: string;
}

export interface AnalysisSummary {
  method: string;
  status: 'significant' | 'not-significant' | 'pending';
  effectEstimate: string;
  ci: string;
  pValue: number;
  sampleSize: number;
}

export interface CorpusDocument {
  id: string;
  source: string;
  date: string;
  relevance: number;
  excerpt: string;
  connectedEntities: string[];
}

export interface GraphEntity {
  id: string;
  name: string;
  type: string;
}
