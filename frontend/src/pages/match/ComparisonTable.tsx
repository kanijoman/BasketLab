/** The statistics of the two teams of a match face to face, in sections, with the better one of each in green. */
import type { MatchComparisonRow } from '@/api/client'
import { cn } from '@/lib/utils'
import { fmtVal } from '../matchFormat'

const SECTION_ORDER = ['General', 'Tiro', 'Cuatro Factores', 'Posesiones', 'Avanzadas']
const ROW = 'grid grid-cols-[1fr_2fr_1fr]'

function groupBySection(rows: MatchComparisonRow[]): Array<{ section: string; rows: MatchComparisonRow[] }> {
  const map = new Map<string, MatchComparisonRow[]>()
  for (const r of rows) {
    if (!map.has(r.section)) map.set(r.section, [])
    map.get(r.section)!.push(r)
  }
  return SECTION_ORDER.filter(s => map.has(s)).map(s => ({ section: s, rows: map.get(s)! }))
}

/** The names over their column, whole: what tells one from the other may be the last word. Below 1024 px those columns are too narrow (on a phone, three letters), so the two share the width (#1428). */
function Names({ home, away }: { home: string; away: string }) {
  const name = 'break-words px-4 py-3 text-xs font-semibold text-ink sm:text-sm'
  return (
    <div className="grid grid-cols-2 border-b border-line bg-surface lg:grid-cols-[1fr_2fr_1fr]">
      <div className={name}>{home}</div>
      <div className="hidden px-4 py-3 text-center text-xs font-semibold uppercase tracking-wider text-ink-faint lg:block">Estadística</div>
      <div className={cn(name, 'text-right')}>{away}</div>
    </div>
  )
}

function ComparisonRow({ row }: { row: MatchComparisonRow }) {
  const homeWins = row.winner === 'home'
  const awayWins = row.winner === 'away'
  const value = 'px-4 py-2.5 text-sm font-semibold tabular-nums'
  const tone = (wins: boolean, loses: boolean) => (wins ? 'text-ok' : loses ? 'text-bad' : 'text-ink-muted')
  return (
    <div className={cn(ROW, 'border-b border-line/40 transition-colors last:border-0 hover:bg-surface-raised/30')}>
      <div className={cn(value, tone(homeWins, awayWins))}>
        {homeWins && <span className="mr-1.5 text-[10px]">▶</span>}
        {fmtVal(row.home_value, row.stat_key)}
      </div>
      <div className="self-center px-4 py-2.5 text-center text-xs text-ink-muted">
        {row.label}
        {row.lower_is_better && <span className="ml-1 text-ink-faint opacity-60" title="Menor es mejor">↓</span>}
      </div>
      <div className={cn(value, 'text-right', tone(awayWins, homeWins))}>
        {fmtVal(row.away_value, row.stat_key)}
        {awayWins && <span className="ml-1.5 text-[10px]">◀</span>}
      </div>
    </div>
  )
}

export default function ComparisonTable({ rows, homeName, awayName }: { rows: MatchComparisonRow[]; homeName: string; awayName: string }) {
  return (
    <div className="card overflow-hidden">
      <Names home={homeName} away={awayName} />
      {groupBySection(rows).map(({ section, rows: sectionRows }) => (
        <div key={section}>
          <div className="border-y border-line/60 bg-surface-raised/60 px-4 py-1.5">
            <span className="text-[10px] font-semibold uppercase tracking-widest text-ink-faint">{section}</span>
          </div>
          {sectionRows.map(row => <ComparisonRow key={row.stat_key} row={row} />)}
        </div>
      ))}
    </div>
  )
}
