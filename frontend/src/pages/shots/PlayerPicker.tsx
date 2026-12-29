/** The players of a team, to see the shots of one: who plays, scores and shoots how, against the league. */
import type { PlayerStat } from '@/api/client'
import EmptyState from '@/components/ui/EmptyState'
import NoData from '@/components/ui/NoData'
import RowButton from '@/components/ui/RowButton'
import Spinner from '@/components/ui/Spinner'
import { cn } from '@/lib/utils'
import { ratingFromQuartiles, ratingTextClass } from '@/lib/zoneRating'

const CELL = 'px-1.5 py-2 sm:px-3'
const FIGURE = `${CELL} text-right tabular-nums`

type Quartiles = Parameters<typeof ratingFromQuartiles>[1]

/** A shooting percentage, coloured against the quartiles of the league */
function Percentage({ value, quartiles }: { value: number | null | undefined; quartiles: Quartiles }) {
  return <td className={cn(FIGURE, 'font-medium', value != null ? ratingTextClass(ratingFromQuartiles(value, quartiles)) : 'text-ink-muted')}>{value != null ? `${value.toFixed(0)}%` : '—'}</td>
}

interface Props {
  team: string
  players: PlayerStat[]
  loading: boolean
  quartiles: Record<string, Quartiles> | null | undefined
  selected: string
  /** The player chosen (empty: none, when the chosen one is pressed again) */
  onSelect: (player: string) => void
}

export default function PlayerPicker({ team, players, loading, quartiles, selected, onSelect }: Props) {
  return (
    <div className="card overflow-hidden p-0">
      <div className="border-b border-line p-3">
        <p className="text-sm font-medium text-ink">Jugadores — {team}</p>
        <p className="mt-0.5 text-xs text-ink-muted">Pulsa un jugador para ver su mapa de tiro</p>
      </div>
      {loading && <div className="flex justify-center p-6"><Spinner label="Cargando los jugadores" /></div>}
      {!loading && players.length === 0 && <NoData><EmptyState title="Sin jugadores" description="No hay estadísticas de jugadores de este equipo." className="py-6" /></NoData>}
      {!loading && players.length > 0 && (
        <div role="region" tabIndex={0} aria-label={`Jugadores de ${team}`} className="max-h-56 overflow-auto">
          <table className="w-full text-sm">
            <thead className="sticky top-0 z-10 bg-canvas">
              <tr className="border-b border-line/50 text-xs uppercase tracking-wide text-ink-muted">
                <th className={cn(CELL, 'text-left font-medium')}>Jugador</th>
                {['Min', 'Pts', '%2P', '%3P'].map(name => <th key={name} className={cn(CELL, 'text-right font-medium')}>{name}</th>)}
              </tr>
            </thead>
            <tbody>
              {players.map(p => {
                const chosen = selected === p.player_id
                const choose = () => onSelect(chosen ? '' : p.player_id)
                return (
                  <tr key={p.player_id} onClick={choose}
                    className={cn('cursor-pointer border-t border-line/50 transition-colors', chosen ? 'bg-secondary/15' : 'hover:bg-surface-raised/50')}>
                    <td className={cn(CELL, 'font-medium', chosen ? 'text-secondary-text' : 'text-ink')}><RowButton onPress={choose} pressed={chosen}>{p.player_name}</RowButton></td>
                    <td className={cn(FIGURE, 'text-ink-muted')}>{p.minutes_per_game.toFixed(0)}</td>
                    <td className={cn(FIGURE, 'text-ink-muted')}>{p.points_per_game.toFixed(1)}</td>
                    <Percentage value={p.fg2_percentage} quartiles={quartiles?.fg2_percentage} />
                    <Percentage value={p.fg3_percentage} quartiles={quartiles?.fg3_percentage} />
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
