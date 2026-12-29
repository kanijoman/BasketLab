/** The shots of a team or a player by zone, against the league. It scrolls sideways where it does not fit: its last columns were cut on a phone (#1428). */
import type { ShotZoneData } from '@/api/client'
import RowButton from '@/components/ui/RowButton'
import Tooltip from '@/components/ui/Tooltip'
import { useChartTheme } from '@/lib/chartTheme'
import { STAT_LABELS } from '@/lib/statLabels'
import { cn } from '@/lib/utils'
import { ratingColor, ratingTextClass } from '@/lib/zoneRating'

const CELL = 'px-1.5 py-2 sm:px-3'
const FIGURE = `${CELL} text-right tabular-nums`
const tip = (stat: string) => `${STAT_LABELS[stat].label}: ${STAT_LABELS[stat].description}`
const HEADERS: [string, string][] = [
  ['T.I.', tip('T.I.')],
  ['T.A.', tip('T.A.')],
  ['%TF', tip('%TF')],
  ['vs liga', 'Diferencia en puntos porcentuales frente a la media de la liga en esta zona'],
  ['Pts', tip('Pts')],
]

const againstLeague = (z: ShotZoneData) => (z.delta_pp != null && z.fga > 0 ? `${z.delta_pp > 0 ? '+' : ''}${z.delta_pp.toFixed(1)} pp${z.low_sample ? ' *' : ''}` : '—')

interface Props {
  zones: ShotZoneData[]
  highlighted: string | null
  /** The zone to highlight on the court (`null`: none, when the highlighted one is pressed again) */
  onHighlight: (zone: string | null) => void
}

export default function ZoneTable({ zones, highlighted, onHighlight }: Props) {
  const chart = useChartTheme()
  return (
    <div role="region" tabIndex={0} aria-label="Estadísticas por zona" className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="text-xs uppercase tracking-wide text-ink-muted">
            <th className={cn(CELL, 'text-left font-medium')}>Zona</th>
            {HEADERS.map(([name, text]) => <th key={name} className={cn(CELL, 'text-right font-medium')}><Tooltip text={text}>{name}</Tooltip></th>)}
          </tr>
        </thead>
        <tbody>
          {zones.map(z => {
            const chosen = highlighted === z.zone
            const choose = () => onHighlight(chosen ? null : z.zone)
            return (
            <tr key={z.zone} onClick={choose} className={cn('cursor-pointer border-t border-line/50 transition-colors', chosen ? 'bg-surface-raised' : 'hover:bg-surface-raised/50')}>
              <td className={cn(CELL, 'text-ink')}>
                <RowButton onPress={choose} pressed={chosen}>
                  <span className="flex items-center gap-1.5">
                    <span className="inline-block h-2 w-2 shrink-0 rounded-full" style={{ backgroundColor: ratingColor(z.fga > 0 ? z.rating : 'none', chart) }} />
                    {z.zone_label}
                  </span>
                </RowButton>
              </td>
              <td className={cn(FIGURE, 'text-ink-muted')}>{z.fgm}</td>
              <td className={cn(FIGURE, 'text-ink-muted')}>{z.fga}</td>
              <td className={cn(FIGURE, 'font-medium', z.fga > 0 ? ratingTextClass(z.rating) : 'text-ink-muted')}>{z.fga > 0 ? `${z.fg_pct.toFixed(1)}%` : '—'}</td>
              <td className={cn(FIGURE, 'text-ink-muted')} title={z.low_sample ? 'Muestra pequeña: valoración poco fiable' : undefined}>{againstLeague(z)}</td>
              <td className={cn(FIGURE, 'text-ink-muted')}>{z.points === 3 ? '3P' : '2P'}</td>
            </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
