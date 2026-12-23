// The review queue of the identity links (#980): the players of FBCYL, FIBA and NCAA that no automatic rule decided, each with the people of FEB he may be. The staff proposes the decision of each pair from here and
// the administrator of the project applies it (#898); the page links nothing by itself: `decisions/links.json` does. The rules are in `src/market/review_queue.py`.
import { useQuery } from '@tanstack/react-query'
import { Link2 } from 'lucide-react'
import EmptyState from '@/components/ui/EmptyState'
import PageHeader from '@/components/ui/PageHeader'
import Spinner from '@/components/ui/Spinner'
import { loadReviewQueue } from './data'
import ReviewCase from './ReviewCase'
import { ProposalsPanel } from './ReviewQueueStaff'
import { byName, REVIEW_SOURCES, ruleOf } from './reviewQueue'

export default function ReviewQueuePage() {
  const queue = useQuery({ queryKey: ['talent-review'], queryFn: loadReviewQueue })
  if (queue.isLoading) return <div className="flex justify-center p-12"><Spinner size="lg" label="Cargando la cola de revisión" /></div>
  const groups = REVIEW_SOURCES.map(([key, label]) => ({ key, label, items: [...(queue.data?.sources[key]?.items ?? [])].sort(byName) })).filter(g => g.items.length > 0)
  return (
    <div className="mx-auto w-full max-w-5xl space-y-6 p-4 sm:p-6">
      <PageHeader title="Revisión de enlaces" subtitle="Jugadores de otras fuentes que ninguna regla automática ha enlazado con su ficha de FEB. El staff propone aquí la decisión y el administrador del proyecto la aplica." />
      {queue.isError && <p role="alert" className="text-sm text-bad">No se ha podido cargar la cola de revisión. Prueba de nuevo más tarde.</p>}
      {!queue.isError && groups.length === 0 && (
        <EmptyState icon={Link2} title="No hay enlaces pendientes de revisión." description="Cuando una regla automática no decida un enlace, aparecerá aquí con sus candidatas y candidatos." />
      )}
      {groups.map(group => (
        <section key={group.key} aria-labelledby={`review-${group.key}`} className="space-y-3">
          <div>
            <h2 id={`review-${group.key}`} className="text-lg font-semibold">
              {group.label}: {group.items.length} {group.items.length === 1 ? 'jugador por revisar' : 'jugadores por revisar'}
            </h2>
            {ruleOf(group.items) && <p className="text-sm text-ink-muted">La regla automática compara {ruleOf(group.items)}.</p>}
          </div>
          <ul className="space-y-3">{group.items.map(item => <ReviewCase key={item.external} source={group.key} item={item} />)}</ul>
        </section>
      ))}
      <ProposalsPanel />
    </div>
  )
}
