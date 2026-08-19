export const formatPValue = (p: number): string => {
  if (p < 0.001) return '< 0.001';
  return p.toFixed(3);
};
