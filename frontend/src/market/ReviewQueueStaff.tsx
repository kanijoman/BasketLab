// What the staff does on the review queue (#980) and the moderation of the project (#898), through `/api/talent` only: an analyst or a club admin PROPOSES a decision for a pair (this player IS / is NOT that
// FEB person) with a reason; the administrator of the project applies or dismisses the pending ones. Nothing here changes a link: applied decisions reach the pipeline as `decisions/links.json`.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import Button from '@/components/ui/Button'
import { Field, Input } from '@/components/ui/Field'
import { TONE_PANEL } from '@/components/ui/tone'
import { canModerate, canPropose, useTalentSession } from './talentSession'
import type { ReviewCandidate, ReviewItem, ReviewSource } from './reviewQueue'

const KEY = ['talent-proposals']
interface Proposal { id: string; clubName: string; source: string; external: string; feb: string; status: 'linked' | 'rejected'; reason: string; state: 'pending' | 'applied' | 'dismissed'; proposedBy: string | null; aliases?: string[] }
const STATE_LABEL = { pending: 'Pendiente', applied: 'Aplicada', dismissed: 'Descartada' }
const STATUS_LABEL = { linked: 'Es la misma persona', rejected: 'No es la misma persona' }

async function send(url: string, method: string, body: unknown): Promise<number> {
  const response = await fetch(url, { method, credentials: 'same-origin', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) })
  return response.status
}

export function ProposeControl({ source, item, candidate }: { source: ReviewSource; item: ReviewItem; candidate: ReviewCandidate }) {
  const session = useTalentSession()
  const client = useQueryClient()
  const aliases = [...(candidate.aliases ?? [])].sort()
  const [status, setStatus] = useState<'linked' | 'rejected' | null>(null)
  const [reason, setReason] = useState('')
  const [done, setDone] = useState(false)
  const propose = useMutation({
    mutationFn: () => send('/api/talent/link-proposals', 'POST', { source, external: item.external, feb: candidate.feb, status, reason: reason.trim(), ...(aliases.length ? { aliases } : {}) }),
    onSuccess: code => { if (code === 201) { setDone(true); setStatus(null); setReason(''); void client.invalidateQueries({ queryKey: KEY }) } },
  })
  if (!canPropose(session)) return null
  if (done) return <p role="status" className="mt-1 text-xs text-ok">Propuesta enviada: la decide el administrador del proyecto.</p>
  const code = propose.data
  const error = code === 409 ? 'Esta propuesta ya se había propuesto.' : code === 400 ? 'La propuesta no es válida.' : code !== undefined && code !== 201 ? 'No se ha podido enviar. Prueba de nuevo.' : propose.isError ? 'No se ha podido enviar. Prueba de nuevo.' : null
  return (
    <div className="mt-1 space-y-2">
      <div className="flex flex-wrap gap-2">
        <Button size="sm" variant="secondary" onClick={() => setStatus('linked')}>Es esta persona</Button>
        <Button size="sm" variant="ghost" onClick={() => setStatus('rejected')}>No es esta persona</Button>
      </div>
      {status && (
        <div className="space-y-2">
          {aliases.length > 0 && <p className="text-xs text-ink-muted">Esta persona figura con otros ids de FEB: {aliases.join(', ')}. La propuesta los reconoce.</p>}
          <Field label={`Motivo (${status === 'linked' ? 'es esta persona' : 'no es esta persona'})`}>
            <Input value={reason} maxLength={500} onChange={e => setReason(e.target.value)} />
          </Field>
          <Button size="sm" loading={propose.isPending} disabled={!reason.trim()} onClick={() => propose.mutate()}>Enviar propuesta</Button>
        </div>
      )}
      {error && <p role="alert" className="text-xs text-bad">{error}</p>}
    </div>
  )
}

export function ProposalsPanel() {
  const session = useTalentSession()
  const client = useQueryClient()
  const moderating = canModerate(session)
  const listed = canPropose(session) || moderating
  const proposals = useQuery({ queryKey: KEY, enabled: listed, retry: false, queryFn: async (): Promise<Proposal[]> => {
    const response = await fetch('/api/talent/link-proposals', { credentials: 'same-origin' })
    if (!response.ok) throw new Error(String(response.status))
    return ((await response.json()) as { proposals: Proposal[] }).proposals
  } })
  const [problem, setProblem] = useState<string | null>(null)
  const resolve = useMutation({
    onMutate: () => setProblem(null),
    mutationFn: async ({ id, state }: { id: string; state: 'applied' | 'dismissed' }) => send(`/api/talent/link-proposals/${encodeURIComponent(id)}`, 'PATCH', { state }),
    onSuccess: code => {
      setProblem(code === 200 ? null : code === 409 ? 'Esa decisión contradice otra ya aplicada (la misma jugadora con otro enlace, o el mismo par aceptado y rechazado).' : 'No se ha podido resolver. Prueba de nuevo.')
      void client.invalidateQueries({ queryKey: KEY })
    },
    onError: () => {                                                    // the network failed: the server may have applied it, so read the list again
      setProblem('No se ha podido resolver. Prueba de nuevo.')
      void client.invalidateQueries({ queryKey: KEY })
    },
  })
  if (!listed) return null
  if (proposals.isError) return <p role="alert" className="text-sm text-bad">No se han podido cargar las propuestas. <Button size="sm" variant="ghost" onClick={() => void proposals.refetch()}>Reintentar</Button></p>
  if (!proposals.data) return null
  const items = proposals.data
  if (items.length === 0 && !moderating) return null
  return (
    <section aria-labelledby="proposals-title" className="space-y-2">
      <h2 id="proposals-title" className="text-lg font-semibold">{moderating ? 'Propuestas por moderar' : 'Propuestas de tu club'}</h2>
      {problem && <p role="alert" className={`rounded-lg border px-3 py-2 text-sm text-ink ${TONE_PANEL.warn}`}>{problem}</p>}
      {items.length === 0 && <p className="text-sm text-ink-muted">No hay propuestas pendientes.</p>}
      <ul className="space-y-2">
        {items.map(p => (
          <li key={p.id} className="rounded-lg border border-line p-3 text-sm">
            <span className="font-medium">{p.external}</span> → {p.feb} · {STATUS_LABEL[p.status]}
            <span className="block text-xs text-ink-muted">{p.clubName} · {STATE_LABEL[p.state]} · {p.reason}</span>
            {p.aliases && p.aliases.length > 0 && <span className="block text-xs text-ink-muted">Reconoce los ids: {p.aliases.join(', ')}</span>}
            {moderating && p.state === 'pending' && (
              <span className="mt-2 flex gap-2">
                <Button size="sm" onClick={() => resolve.mutate({ id: p.id, state: 'applied' })}>Aplicar</Button>
                <Button size="sm" variant="ghost" onClick={() => resolve.mutate({ id: p.id, state: 'dismissed' })}>Descartar</Button>
              </span>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}
