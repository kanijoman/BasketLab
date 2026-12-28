// A player of the review queue (#1401): who he is and the people of FEB he may be, each with what it takes to decide (the birth, where he played, what the rule saw) and his profile in another tab, so the place in
// the list is not lost. The words and the types are in `reviewQueue.ts`; the buttons of the staff in `ReviewQueueStaff.tsx`.
import { ExternalLink } from 'lucide-react'
import { Link } from 'react-router-dom'
import { linkedTo, type Applied } from './reviewDecisions'
import { DecideControl, ProposeControl } from './ReviewQueueStaff'
import { sharedText, SOURCE_NAME, type ReviewItem, type ReviewSeason, type ReviewSource } from './reviewQueue'

const LINES = 3
/** The names of two ids of FEB are the same: what tells them apart is the number. */
export const idLine = (source: ReviewSource, id: string) => source === 'feb' && `Id de FEB: ${id}`

interface Person { id: string; name: string | null; birth: string | null; trail?: ReviewSeason[] }

/** The name opens the profile, which only who played has. */
function Name({ id, name, trail }: Person) {
  if (!trail?.some(s => s.competition)) return <>{name ?? id}</>
  return (
    <Link to={`/jugador/${encodeURIComponent(id)}`} target="_blank" rel="noopener" className="text-accent-text hover:underline">
      {name ?? id}<ExternalLink className="ml-1 inline h-3 w-3" aria-hidden="true" /><span className="sr-only"> (se abre en otra pestaña)</span>
    </Link>
  )
}

interface FactsProps extends Omit<Person, 'id' | 'name'> {
  more?: Array<string | null | false>
  /** What a season with no competition means: nothing, where whoever wrote it does not know if there were games. */
  noGames?: string | null
}
/** The facts of a person, a line each. */
export function Facts({ birth, trail = [], more = [], noGames = 'en plantilla, sin partidos' }: FactsProps) {
  const rest = trail.length - LINES
  const seasons = trail.slice(0, LINES).map(s => [s.team, s.competition ?? noGames, s.season].filter(Boolean).join(' · '))
  const lines = [birth && `Nacimiento: ${birth}`, ...seasons, rest > 0 && `y ${rest} más en su ficha`, ...more]
  return <ul className="space-y-0.5 text-xs text-ink-muted">{lines.filter(Boolean).map((line, i) => <li key={i} className="break-words">{line}</li>)}</ul>
}

interface Props {
  source: ReviewSource
  item: ReviewItem
  /** What is decided, for the administrator of the project: who gets it decides here (#1400); the others propose, or only read. */
  applied: Applied | null
  /** The name of another player of the queue. */
  nameOf: (id: string) => string
}

export default function ReviewCase({ source, item, applied, nameOf }: Props) {
  const takenBy = (c: ReviewItem['candidates'][number]) => [...new Set([...(c.taken_by ?? []), ...(applied ? linkedTo(applied, source, item, c).map(nameOf) : [])])]
  return (
    <li className="card grid gap-3 p-3 md:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
      <div className="min-w-0 space-y-1">
        <h3 className="break-words text-sm font-semibold text-ink"><Name id={item.external} name={item.name} birth={item.birth} trail={item.trail} /></h3>
        <Facts birth={item.birth} trail={item.trail} more={[!item.trail?.length && item.clubs.join(' · '), idLine(source, item.external)]} />
      </div>
      <div className="min-w-0">
        {/* on a phone the candidates go under the player and look like him; on a wide screen the column says it, and to a screen reader the name of the list */}
        <p aria-hidden="true" className="mb-2 text-xs font-medium text-ink-muted md:hidden">Puede ser:</p>
        <ul aria-label={`Personas de FEB que pueden ser ${item.name ?? item.external}`} className="divide-y divide-line/60">
          {item.candidates.map(candidate => (
            <li key={candidate.feb} className="space-y-1 py-3 first:pt-0 last:pb-0">
              <p className="break-words text-sm font-medium text-ink"><Name id={candidate.feb} name={candidate.name} birth={candidate.birth} trail={candidate.trail} /></p>
              <Facts birth={candidate.birth} trail={candidate.trail} more={[
                idLine(source, candidate.feb),
                candidate.shared ? sharedText(source, candidate.shared) : null,
                candidate.aliases?.length ? `Con otros ids de FEB: ${[...candidate.aliases].sort().join(', ')}` : null,
              ]} />
              {takenBy(candidate).length > 0 && <p className="text-xs font-medium text-warn-text">Ya enlazada en {SOURCE_NAME[source]} como {takenBy(candidate).join(', ')}</p>}
              {applied ? <DecideControl source={source} item={item} candidate={candidate} applied={applied} /> : <ProposeControl source={source} item={item} candidate={candidate} />}
            </li>
          ))}
        </ul>
      </div>
    </li>
  )
}
