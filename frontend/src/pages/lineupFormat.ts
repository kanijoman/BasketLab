// How the lineups page writes its figures (#1166: FTr is a percentage like the other three factors).
const PERCENT_KEYS = ['efg_pct', 'tov_pct', 'orb_pct', 'ftr']

export function fmtStat(val: number | undefined, key: string): string {
  if (val == null) return '—'
  if (PERCENT_KEYS.includes(key)) return `${val.toFixed(1)}%`
  if (key === 'plus_minus') return val > 0 ? `+${val}` : String(val)
  return val.toFixed(1)
}

export function fmtDiff(diff: number): string {
  const v = Math.abs(diff).toFixed(1)
  if (diff > 0) return `+${v}`
  if (diff < 0) return `-${v}`
  return '0'
}
