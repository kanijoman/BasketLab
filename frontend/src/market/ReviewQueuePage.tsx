// The review queue of the identity links (#980), read-only: the players of FBCYL, FIBA and NCAA that no automatic rule decided, each with its candidates in FEB and the words they share. The staff
// decides outside this page (`decisions/links.json`, #1027); nothing here links a player, so there is no button to do it. The rules are in `src/market/review_queue.py`.
import { useQuery } from '@tanstack/react-query'
import type { ColumnDef } from '@tanstack/react-table'
import { Link2 } from 'lucide-react'
import DataTable from '@/components/ui/DataTable'
import EmptyState from '@/components/ui/EmptyState'
import PageHeader from '@/components/ui/PageHeader'
import Spinner from '@/components/ui/Spinner'
import { loadReviewQueue } from './data'
import { REVIEW_METHOD_LABEL, REVIEW_SHARED_LABEL, REVIEW_SOURCES, type ReviewItem } from './reviewQueue'

const dash = <span className="text-ink-faint" title="Sin dato">—</span>

const columns: ColumnDef<ReviewItem, unknown>[] = [
  { id: 'player', header: 'Jugador', accessorFn: i => i.name ?? i.external, cell: c => <span className="font-medium">{c.row.original.name ?? c.row.original.external}</span>, size: 200 },
  { id: 'birth', header: 'Nacimiento', accessorFn: i => i.birth ?? '', cell: c => c.row.original.birth ?? dash, size: 110 },
  { id: 'clubs', header: 'Club', accessorFn: i => i.clubs.join(' · '), cell: c => (c.row.original.clubs.length ? c.row.original.clubs.join(' · ') : dash), size: 200 },
  { id: 'method', header: 'Por qué no decidió la regla', accessorFn: i => i.method ?? '', cell: c => REVIEW_METHOD_LABEL[c.row.original.method ?? ''] ?? dash, size: 180 },
  {
    id: 'candidates', header: 'Candidatas y candidatos en FEB', enableSorting: false, size: 320,
    cell: c => (
      <ul className="space-y-2">
        {c.row.original.candidates.map(cand => (
          <li key={cand.feb}>
            <span className="font-medium">{cand.name ?? cand.feb}</span>
            <span className="block text-xs text-ink-muted">{cand.team ?? 'sin fila publicada'}{cand.season ? ` · ${cand.season}` : ''}</span>
            <span className="block text-xs text-ink-muted">{cand.shared.length ? `en común: ${cand.shared.map(w => REVIEW_SHARED_LABEL[w] ?? w).join(', ')}` : 'sin palabras en común'}</span>
          </li>
        ))}
      </ul>
    ),
  },
]

export default function ReviewQueuePage() {
  const queue = useQuery({ queryKey: ['talent-review'], queryFn: loadReviewQueue })
  if (queue.isLoading) return <div className="flex justify-center p-12"><Spinner size="lg" label="Cargando la cola de revisión" /></div>
  const groups = REVIEW_SOURCES.map(([key, label]) => ({ key, label, items: queue.data?.sources[key]?.items ?? [] })).filter(g => g.items.length > 0)
  return (
    <div className="mx-auto w-full max-w-7xl space-y-6 p-4 sm:p-6">
      <PageHeader title="Revisión de enlaces" subtitle="Jugadores de otras fuentes que ninguna regla automática ha enlazado con su ficha de FEB. Solo lectura: la decisión se toma fuera de esta página." />
      {queue.isError && <p role="alert" className="text-sm text-bad">No se ha podido cargar la cola de revisión. Prueba de nuevo más tarde.</p>}
      {!queue.isError && groups.length === 0 && (
        <EmptyState icon={Link2} title="No hay enlaces pendientes de revisión." description="Cuando una regla automática no decida un enlace, aparecerá aquí con sus candidatas y candidatos." />
      )}
      {groups.map(group => (
        <section key={group.key} aria-labelledby={`review-${group.key}`} className="space-y-2">
          <h2 id={`review-${group.key}`} className="text-lg font-semibold">
            {group.label}: {group.items.length} {group.items.length === 1 ? 'jugador por revisar' : 'jugadores por revisar'}
          </h2>
          <DataTable columns={columns} data={group.items} searchable={false} ariaLabel={`Enlaces pendientes de ${group.label}`} emptyMessage="Ningún enlace pendiente." />
        </section>
      ))}
    </div>
  )
}
