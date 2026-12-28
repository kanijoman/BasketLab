// What the staff does on the review queue (#980): an analyst or a club admin PROPOSES a decision for a pair (this player IS / is NOT that FEB person) with a reason; the administrator of the project applies or
// dismisses the ones that wait (#898), decides a pair with no proposal and takes a decision back (#1400). The requests are in `useProposals.ts` and what the decisions make of a case in `reviewDecisions.ts`.
import { useCallback, useRef, useState } from 'react'
import Badge from '@/components/ui/Badge'
import Button from '@/components/ui/Button'
import { Field, Input } from '@/components/ui/Field'
import { TONE_PANEL } from '@/components/ui/tone'
import { decisionOn, isLinked, type Applied } from './reviewDecisions'
import type { ReviewCandidate, ReviewItem, ReviewSource } from './reviewQueue'
import { once, statusOf } from './staffApi'
import { canPropose, useTalentSession } from './talentSession'
import { refusal, useModeration, useProposing, type LinkStatus, type Pair, type useProposals } from './useProposals'

const STATE_LABEL = { pending: 'Pendiente', applied: 'Aplicada', dismissed: 'Descartada' }
const STATUS_LABEL = { linked: 'Es la misma persona', rejected: 'No es la misma persona' }

interface PairProps { source: ReviewSource; item: ReviewItem; candidate: ReviewCandidate }
/** The pair as the server wants it, with the other FEB ids of the person, which the page shows (#1370): the decision keeps who she was when it was taken. */
const pairOf = ({ source, item, candidate }: PairProps): Pair => ({ source, external: item.external, feb: candidate.feb, ...(candidate.aliases?.length ? { aliases: [...candidate.aliases].sort() } : {}) })
// Every button here is replaced by another when the answer arrives («Deshacer» where «Es esta persona» was, the next proposal where this one was): hence `once`.
const Problem = ({ text }: { text: string | null }) => (text ? <p role="alert" className="text-xs text-bad">{text}</p> : null)

export function ProposeControl(pair: PairProps) {
  const session = useTalentSession()
  const [status, setStatus] = useState<LinkStatus | null>(null)
  const [reason, setReason] = useState('')
  const [done, setDone] = useState(false)
  const propose = useProposing(() => { setDone(true); setStatus(null); setReason('') })
  if (!canPropose(session)) return null
  if (done) return <p role="status" className="text-xs text-ok">Propuesta enviada: la decide el administrador del proyecto.</p>
  const code = statusOf(propose.error)
  return (
    <div className="space-y-2 pt-1">
      <div className="flex flex-wrap gap-2">
        <Button size="sm" variant="secondary" onClick={() => setStatus('linked')}>Es esta persona</Button>
        <Button size="sm" variant="ghost" onClick={() => setStatus('rejected')}>No es esta persona</Button>
      </div>
      {status && (
        <div className="space-y-2">
          <Field label={`Motivo (${status === 'linked' ? 'es esta persona' : 'no es esta persona'})`}>
            <Input value={reason} maxLength={500} onChange={e => setReason(e.target.value)} />
          </Field>
          <Button size="sm" loading={propose.isPending} disabled={!reason.trim()} onClick={() => propose.mutate({ ...pairOf(pair), status, reason: reason.trim() })}>Enviar propuesta</Button>
        </div>
      )}
      <Problem text={code === 409 ? 'Esta propuesta ya se había propuesto.' : code === 400 ? 'La propuesta no es válida.' : propose.isError ? 'No se ha podido enviar. Prueba de nuevo.' : null} />
    </div>
  )
}

const ANSWERS: Array<[LinkStatus, string]> = [['linked', 'Es esta persona'], ['rejected', 'No es esta persona']]

/** The administrator of the project decides the pair with one press, and can take it back (#1400). `linked`: a rule says already that they are the same person (#1413), so what is left to say is that they are not. */
export function DecideControl({ applied, linked = false, ...pair }: PairProps & { applied: Applied; linked?: boolean }) {
  const { decide, undo } = useModeration()
  // the button that was pressed is gone when the pair changes: the focus goes to the first one that replaces it, or the keyboard would start again from the top of the page
  const pressed = useRef(false)
  const focus = useCallback((button: HTMLButtonElement | null) => { if (button && pressed.current) { pressed.current = false; button.focus() } }, [])
  const press = (run: () => void) => once(() => { pressed.current = true; decide.reset(); undo.reset(); run() })
  const found = decisionOn(applied, pair.source, pair.item, pair.candidate)
  // the server may have done what it did not answer to, and the list, read again, says so: then nothing failed
  const failed = found ? undo.error ?? (decide.variables?.status === found.decision.status ? null : decide.error) : decide.error
  const problem = <Problem text={refusal(failed)} />
  if (!found) {
    if (isLinked(applied, pair.source, pair.item)) return problem
    const choose = (status: LinkStatus) => press(() => decide.mutate({ ...pairOf(pair), status }))
    const saving = decide.isPending ? decide.variables.status : null
    return (
      <div className="space-y-2 pt-1">
        <div className="flex flex-wrap gap-2">
          {ANSWERS.filter(([status]) => !linked || status === 'rejected').map(([status, label], i) => (
            <Button key={status} ref={i === 0 ? focus : undefined} size="sm" variant={i === 0 ? 'secondary' : 'ghost'} loading={saving === status} disabled={saving !== null} onClick={choose(status)}>{label}</Button>
          ))}
        </div>
        {problem}
      </div>
    )
  }
  const { decision, lapsed } = found
  return (
    <div className="space-y-2 pt-1">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={lapsed ? 'warn' : decision.status === 'linked' ? 'ok' : 'neutral'}>{decision.status === 'linked' ? 'Es esta persona' : 'No es esta persona'}</Badge>
        <Button ref={focus} size="sm" variant="ghost" loading={undo.isPending} onClick={press(() => undo.mutate(decision.id))}>Deshacer</Button>
      </div>
      {decision.clubName && <p className="text-xs text-ink-muted">A propuesta de {decision.clubName}</p>}
      {lapsed && <p className="text-xs text-warn-text">Ya no cuenta: la regla ya no ve posible esta pareja, o uno de los dos ya no está en los datos. Puedes deshacerla.</p>}
      {problem}
    </div>
  )
}

interface ListProps { proposals: ReturnType<typeof useProposals>; moderating: boolean }

/** What could not be read of the proposals and the decisions, if anything. With no list there is nothing to decide on; with one that could not be read again there is, because the server refuses what contradicts what it
 *  lacks. */
export function ListProblem({ proposals, moderating }: ListProps) {
  const retry = <Button size="sm" variant="ghost" loading={proposals.isFetching} onClick={() => void proposals.refetch()}>Reintentar</Button>
  if (proposals.isLoadingError) return <p role="alert" className="text-sm text-bad">No se han podido cargar las propuestas{moderating && ' ni lo ya decidido, y sin eso no se puede decidir'}. {retry}</p>
  return proposals.isRefetchError ? <p role="alert" className="text-sm text-warn-text">No se ha podido actualizar la lista: puede faltar lo último que se ha decidido. {retry}</p> : null
}

/** The proposals: the administrator of the project (`moderating`) answers the ones that wait; a club sees its own with their state. They come from the page, which is who asks for them: a panel that asked too would do
 *  it again each time the page put it back after a failure. */
export function ProposalsPanel({ proposals, moderating, nameOf }: ListProps & { nameOf: (id: string) => string }) {
  const { resolve } = useModeration()
  const notice = <ListProblem proposals={proposals} moderating={moderating} />
  if (proposals.isLoadingError) return notice
  const items = (proposals.data ?? []).filter(p => !moderating || p.state === 'pending')
  const asked = resolve.variables
  const saved = asked && (proposals.data?.find(p => p.id === asked.id)?.state ?? 'dismissed') === asked.state          // as in a pair; the list does not have what was dismissed
  const problem = saved ? null : refusal(resolve.error)
  if (items.length === 0 && !problem) return notice
  return (
    <>
      {notice}
      <section aria-labelledby="proposals-title" className="space-y-2">
        <h2 id="proposals-title" className="text-lg font-semibold">{moderating ? 'Propuestas por moderar' : 'Propuestas de tu club'}</h2>
        {problem && <p role="alert" className={`rounded-lg border px-3 py-2 text-sm text-ink ${TONE_PANEL.warn}`}>{problem}</p>}
        <ul className="space-y-2">
          {items.map(p => (
            <li key={p.id} className="break-words rounded-lg border border-line p-3 text-sm">
              <span className="font-medium">{nameOf(p.external)} → {nameOf(p.feb)}</span> · {STATUS_LABEL[p.status]}
              <span className="block text-xs text-ink-muted">{p.clubName} · {STATE_LABEL[p.state]} · {p.reason}</span>
              {p.aliases && p.aliases.length > 0 && <span className="block text-xs text-ink-muted">Con otros ids de FEB: {p.aliases.join(', ')}</span>}
              {moderating && (
                <span className="mt-2 flex gap-2">
                  <Button size="sm" disabled={resolve.isPending} onClick={once(() => resolve.mutate({ id: p.id, state: 'applied' }))}>Aplicar</Button>
                  <Button size="sm" variant="ghost" disabled={resolve.isPending} onClick={once(() => resolve.mutate({ id: p.id, state: 'dismissed' }))}>Descartar</Button>
                </span>
              )}
            </li>
          ))}
        </ul>
      </section>
    </>
  )
}
