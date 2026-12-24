// The review queue of the identity links (#980): the players of FBCYL, FIBA and NCAA that no automatic rule decided, each with the people of FEB he may be. An analyst of a club proposes the decision of a pair and the
// administrator of the project decides (#898, #1400); the page links nothing by itself: `decisions/links.json` does, with the next publication. The rules are in `src/market/review_queue.py`.
import { useQuery } from '@tanstack/react-query'
import { Link2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import Checkbox from '@/components/ui/Checkbox'
import EmptyState from '@/components/ui/EmptyState'
import PageHeader from '@/components/ui/PageHeader'
import Spinner from '@/components/ui/Spinner'
import { loadReviewQueue } from './data'
import ReviewCase from './ReviewCase'
import { appliedOf, casesOf, isDecided, isUntouched, type Applied } from './reviewDecisions'
import { ProposalsPanel } from './ReviewQueueStaff'
import { byName, namesIn, REVIEW_SOURCES, ruleOf } from './reviewQueue'
import { canModerate, useTalentSession } from './talentSession'
import { useProposals, type Proposal } from './useProposals'

const INTRO = 'Jugadores de otras fuentes que ninguna regla automática ha enlazado con su ficha de FEB.'

/** What is decided now and what was when the visit began, for the administrator of the project (null for anybody else, and while it is not known). */
function useApplied(proposals: Proposal[] | undefined): { applied: Applied | null; before: Applied | null } {
  const applied = useMemo(() => (proposals ? appliedOf(proposals) : null), [proposals])
  const [before, setBefore] = useState<Applied | null>(null)
  if (applied && !before) setBefore(applied)
  return { applied, before }
}

export default function ReviewQueuePage() {
  const moderating = canModerate(useTalentSession())
  const queue = useQuery({ queryKey: ['talent-review'], queryFn: loadReviewQueue })
  const proposals = useProposals()
  const { applied, before } = useApplied(moderating ? proposals.data : undefined)
  const nameOf = useMemo(() => namesIn(queue.data), [queue.data])
  const [all, setAll] = useState(false)
  if (queue.isLoading || (moderating && proposals.isLoading)) return <div className="flex justify-center p-12"><Spinner size="lg" label="Cargando la cola de revisión" /></div>

  const sources = REVIEW_SOURCES.map(([key, label]) => {
    const block = queue.data?.sources[key]
    const cases = (applied ? casesOf(block) : [...(block?.items ?? [])]).sort(byName)
    // what is decided during the visit stays in its place, with its «Deshacer»; only what already was when it began gets out of the way
    const old = applied && before ? cases.filter(c => isDecided(applied, key, c) && isUntouched(before, applied, key, c)) : []
    return { key, label, rule: ruleOf(cases), waiting: applied ? cases.filter(c => !isDecided(applied, key, c)).length : cases.length, hidden: old.length, shown: all ? cases : cases.filter(c => !old.includes(c)) }
  })
  const groups = sources.filter(s => s.shown.length > 0)
  const hidden = sources.reduce((sum, s) => sum + s.hidden, 0)
  return (
    <div className="mx-auto w-full max-w-5xl space-y-6 p-4 sm:p-6">
      <PageHeader title="Revisión de enlaces" subtitle={`${INTRO} ${moderating ? 'Di quién es cada uno: se guarda al momento y llega a las fichas con la siguiente publicación diaria.' : 'El staff propone aquí la decisión y el administrador del proyecto la aplica.'}`} />
      {queue.isError && <p role="alert" className="text-sm text-bad">No se ha podido cargar la cola de revisión. Prueba de nuevo más tarde.</p>}
      {moderating && <ProposalsPanel proposals={proposals} moderating nameOf={nameOf} />}
      {hidden > 0 && <Checkbox label={`Ver también los ya decididos (${hidden})`} checked={all} onChange={e => setAll(e.target.checked)} />}
      {!queue.isError && groups.length === 0 && (
        <EmptyState icon={Link2} title="No hay enlaces pendientes de revisión." description="Cuando una regla automática no decida un enlace, aparecerá aquí con sus candidatas y candidatos." />
      )}
      {groups.map(group => (
        <section key={group.key} aria-labelledby={`review-${group.key}`} className="space-y-3">
          <div>
            <h2 id={`review-${group.key}`} className="text-lg font-semibold">
              {group.label}: {group.waiting === 0 ? 'todo revisado' : `${group.waiting} ${group.waiting === 1 ? 'jugador por revisar' : 'jugadores por revisar'}`}
            </h2>
            {group.rule && <p className="text-sm text-ink-muted">La regla automática compara {group.rule}.</p>}
          </div>
          <ul className="space-y-3">{group.shown.map(item => <ReviewCase key={item.external} source={group.key} item={item} applied={applied} nameOf={nameOf} />)}</ul>
        </section>
      ))}
      {!moderating && <ProposalsPanel proposals={proposals} moderating={false} nameOf={nameOf} />}
    </div>
  )
}
