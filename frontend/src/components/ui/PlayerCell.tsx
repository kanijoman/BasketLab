/**
 * The player of a row (#1428), as `TeamCell` is its team: the name in up to two lines, whole in its tooltip (never cut without a hint), and the label of who has left the team.
 * `playerColumn()` is the player column of every table, with its width, so no page writes its own. Guide: docs/UI.md.
 */
import type { ColumnDef } from '@tanstack/react-table'
import { cn } from '@/lib/utils'
import Badge from './Badge'

/** Two lines of 160 px hold all but one in a thousand of the names of FEB and FBCYL (33 letters; the longest has 44). */
export const PLAYER_COLUMN_SIZE = 160

interface Props {
  name: string
  /** Has left the team (a baja in the line of the FEB, #1082): stays in the table, dimmed and labelled, because the figures are still in the team's totals */
  gone?: boolean
}

export default function PlayerCell({ name, gone = false }: Props) {
  return (
    <span className="flex min-w-0 flex-wrap items-center gap-x-2">
      <span title={name} className={cn('line-clamp-2 break-words font-medium leading-tight', gone ? 'text-ink-muted' : 'text-ink')}>{name}</span>
      {gone && <Badge tone="outline" title="Ya no está en el equipo: su ficha de la FEB tiene fecha de baja. Sus estadísticas siguen en los totales del equipo.">Baja</Badge>}
    </span>
  )
}

/** The player column of a table whose rows have `player_name` (and `player_id`, to label those in `left`). */
export function playerColumn<T extends { player_name: string; player_id: string }>({ left }: { left?: ReadonlySet<string> } = {}): ColumnDef<T, unknown> {
  return {
    id: 'player_name',
    accessorKey: 'player_name',
    header: 'Jugador',
    size: PLAYER_COLUMN_SIZE,
    enableSorting: true,
    cell: ({ getValue, row }) => <PlayerCell name={getValue() as string} gone={left?.has(String(row.original.player_id))} />,
  }
}
