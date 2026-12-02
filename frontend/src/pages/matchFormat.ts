// How the match analysis writes its figures (#1166: FTr is a percentage like the other three factors).
const PERCENT_KEYS = ['fg_pct', 'two_pct', 'three_pct', 'ft_pct', 'efg_pct', 'tov_pct', 'orb_pct', 'ftr']

export function fmtVal(v: number, key: string): string {
  if (v == null) return '—'
  if (PERCENT_KEYS.includes(key)) return `${v.toFixed(1)}%`
  if (key === 'possessions') return v.toFixed(1)
  if (['oer', 'der', 'net_rtg'].includes(key)) return v.toFixed(1)
  return Number.isInteger(v) ? String(v) : v.toFixed(1)
}
