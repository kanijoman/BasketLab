/** What a basic scoresheet does not write (issue #1440): most FBCYL competitions keep one. The engine recognises it (src/live_core/scoresheet.py) and stops talking about what nobody
 *  writes; the staff has to know that this silence is not a zero. */
import type { Scoresheet } from '../engine/types'

export const BASIC_SCORESHEET = 'Acta básica: no apunta rebotes, asistencias, robos, tapones, pérdidas ni faltas recibidas.'

export default function ScoresheetNotice({ scoresheet }: { scoresheet?: Scoresheet }) {
  if (scoresheet !== 'basic') return null
  return <p className="formation-status" data-state="unknown" role="status" aria-label="Acta básica">{BASIC_SCORESHEET} No hay avisos de eso y el ritmo es aproximado.</p>
}
