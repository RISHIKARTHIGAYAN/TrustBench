export function fmtPct(val: number | null | undefined, digits = 1): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '—';
  return `${(val * 100).toFixed(digits)}%`;
}

export function fmtNum(val: number | null | undefined, digits = 4): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '—';
  return val.toFixed(digits);
}

export function fmtMs(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '—';
  return `${val.toFixed(1)} ms`;
}

export function fmtDate(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString();
}

export type BenchmarkType = 'Full benchmark' | 'Quick test' | 'Custom benchmark';

export function classifyBenchmark(
  totalCases: number,
  scenarioCount?: number,
): BenchmarkType {
  if (scenarioCount !== undefined) {
    if (scenarioCount === 7 && totalCases >= 70 && totalCases / scenarioCount >= 10) {
      return 'Full benchmark';
    }
    if (totalCases <= 7) return 'Quick test';
    return 'Custom benchmark';
  }
  if (totalCases >= 70) return 'Full benchmark';
  if (totalCases <= 7) return 'Quick test';
  return 'Custom benchmark';
}
