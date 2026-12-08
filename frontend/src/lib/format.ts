export function formatMYR(amount: number | undefined | null, decimals = 2): string {
  const val = Number(amount || 0);
  return `RM ${val.toLocaleString('en-MY', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })}`;
}

export function formatCompactMYR(amount: number | undefined | null): string {
  const val = Number(amount || 0);
  if (Math.abs(val) >= 1_000_000) return `RM ${(val / 1_000_000).toFixed(2)}M`;
  if (Math.abs(val) >= 1_000) return `RM ${(val / 1_000).toFixed(1)}k`;
  return formatMYR(val, 0);
}

export function formatPercent(val: number | undefined | null, decimals = 1): string {
  const n = Number(val || 0);
  return `${n >= 0 ? '+' : ''}${n.toFixed(decimals)}%`;
}

export function cn(...classes: Array<string | false | null | undefined>): string {
  return classes.filter(Boolean).join(' ');
}
