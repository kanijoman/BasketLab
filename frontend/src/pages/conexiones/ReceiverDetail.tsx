/** The detail of one player (issue #773): as a receiver, how much of his scoring comes from assists, who feeds him and where he scores with and without an assist; as a passer (``PasserSection``), who he finds and from where they score. */
import type { Passer, Receiver } from '@/api/assistConnections'
import AssistZoneCourt from '@/components/AssistZoneCourt'
import PasserSection from './PasserSection'
import { pct } from './format'
import type { Court } from '@/lib/courts'

function Figure({ label, value, hint }: { label: string; value: string; hint: string }) {
  return (
    <div className="card p-3">
      <p className="text-xs font-medium text-ink-muted uppercase tracking-wide">{label}</p>
      <p className="text-2xl font-bold text-ink leading-none mt-1">{value}</p>
      <p className="text-xs text-ink-faint mt-1">{hint}</p>
    </div>
  )
}

interface Props {
  name: string
  receiver: Receiver | null
  passer: Passer | null
  /** The lines of the source of the competition (#1223). */
  court?: Court
}

export default function ReceiverDetail({ name, receiver, passer, court }: Props) {
  const feeders = receiver?.from ?? []
  const biggest = Math.max(1, ...feeders.map(f => f.count))
  return (
    <section aria-label={`Detalle de ${name}`} className="card p-4 space-y-4">
      <h2 className="text-lg font-semibold text-ink">{name}</h2>
      {receiver ? (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            <Figure label="Canastas asistidas" value={pct(receiver.assisted_pct)} hint={`${receiver.received} de ${receiver.fgm} canastas de campo`} />
            <Figure label="Puntos asistidos" value={pct(receiver.assisted_points_pct)} hint={`${receiver.assisted_points} de ${receiver.points} puntos de campo`} />
            <Figure label="Canastas creadas por él" value={String(receiver.unassisted)} hint="anotadas sin que nadie le asista" />
          </div>
          {receiver.received === 0 && <p className="text-sm text-ink-muted">{name} no ha anotado con asistencia: todo lo que ha metido se lo ha creado él.</p>}
          {feeders.length > 0 && (
            <div className="space-y-1">
              <h3 className="text-sm font-semibold text-ink">Quién le surte de balones</h3>
              <ul className="space-y-1">
                {feeders.map(f => (
                  <li key={f.player_id} className="flex items-center gap-2 text-sm">
                    <span className="w-40 truncate text-ink">{f.name}</span>
                    <span aria-hidden className="h-2 rounded bg-accent" style={{ width: `${(100 * f.count) / biggest}%`, maxWidth: '40%' }} />
                    <span className="text-ink-muted">{f.count}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <div className="space-y-1">
            <h3 className="text-sm font-semibold text-ink">Desde dónde anota: con asistencia y sin ella</h3>
            <AssistZoneCourt zones={receiver.zones} withoutZone={receiver.without_zone} court={court} />
          </div>
        </>
      ) : (
        <p className="text-sm text-ink-muted">{name} no figura entre los anotadores de este equipo.</p>
      )}
      {passer && <PasserSection key={passer.player_id} passer={passer} court={court} />}
    </section>
  )
}
