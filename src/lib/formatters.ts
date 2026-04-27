export const formatPValue = (p: number): string => {
  if (p < 0.001) return '< 0.001';
  return p.toFixed(3);
};

export const formatPercent = (val: number, decimals: number = 1): string => {
  return `${val > 0 ? '+' : ''}${val.toFixed(decimals)}%`;
};

export const formatCurrency = (val: number): string => {
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: 0,
  }).format(val);
};

export const formatNumber = (val: number): string => {
  return new Intl.NumberFormat('en-US', {
    notation: 'compact',
    compactDisplay: 'short',
  }).format(val);
};
