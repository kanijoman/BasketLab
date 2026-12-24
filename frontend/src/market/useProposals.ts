// What the staff wrote about the identity links, through `/api/talent` only: the proposals of a club for its people (#980); for the administrator of the project, the ones that wait (#898) and every decision that is
// applied (#1400). Nothing here changes a link: what is applied reaches the pipeline as `decisions/links.json`, and the profiles with the next publication.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { ReviewSource } from './reviewQueue'
import { canModerate, canPropose, useTalentSession } from './talentSession'

export const PROPOSALS = ['talent-proposals']
const PROPOSALS_URL = '/api/talent/link-proposals'
const DECISIONS_URL = '/api/talent/link-decisions'

export type LinkStatus = 'linked' | 'rejected'
/** `clubName` is null in what the administrator of the project decided with no proposal of a club. */
export interface Proposal { id: string; clubName: string | null; source: string; external: string; feb: string; status: LinkStatus; reason: string; state: 'pending' | 'applied' | 'dismissed'; proposedBy: string | null; aliases?: string[] }
export interface Pair { source: ReviewSource; external: string; feb: string; aliases?: string[] }

/** The server did not do it (`status`), or there was no answer (`null`). */
class Refused extends Error {
  constructor(readonly status: number | null) { super(`refused: ${status}`) }
}
async function request(method: string, url: string, body?: unknown): Promise<Response> {
  const response = await fetch(url, { method, credentials: 'same-origin', headers: { 'content-type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) }).catch(() => null)
  if (!response?.ok) throw new Refused(response?.status ?? null)
  return response
}

export const statusOf = (error: unknown): number | null => (error instanceof Refused ? error.status : null)
/** Why it could not be saved, in words. */
export function refusal(error: unknown): string | null {
  if (!error) return null
  const status = statusOf(error)
  if (status === 409) return 'Esa decisión contradice otra ya aplicada (el mismo jugador con otro enlace, o el mismo par aceptado y rechazado).'
  if (status === 401) return 'Tu sesión ha caducado. Vuelve a entrar para seguir.'
  return 'No se ha podido guardar. Prueba de nuevo.'
}

export function useProposals() {
  const session = useTalentSession()
  return useQuery({ queryKey: PROPOSALS, enabled: canPropose(session) || canModerate(session), retry: false, queryFn: async () => ((await (await request('GET', PROPOSALS_URL)).json()) as { proposals: Proposal[] }).proposals })
}

/** The answers of the administrator of the project: apply or dismiss what a club proposed, decide a pair with no proposal and take a decision back. A decision and its undoing change the list with the answer of the
 *  server, without reading it again (it goes case after case), unless the list is behind: a read on its way may have begun before this, and after one that failed anything can be missing. Whatever fails reads it again,
 *  because somebody else may have decided or the answer may have got lost. */
export function useModeration() {
  const client = useQueryClient()
  const again = () => client.invalidateQueries({ queryKey: PROPOSALS })                                         // and it drops the read that was on its way
  const change = (update: (list: Proposal[]) => Proposal[]) => {
    const read = client.getQueryState(PROPOSALS)
    const behind = read?.fetchStatus === 'fetching' || read?.status === 'error'
    client.setQueryData<Proposal[]>(PROPOSALS, list => list && update(list))
    if (behind) void again()
  }
  const resolve = useMutation({ mutationFn: ({ id, state }: { id: string; state: 'applied' | 'dismissed' }) => request('PATCH', `${PROPOSALS_URL}/${encodeURIComponent(id)}`, { state }), onSettled: again })
  const decide = useMutation({
    mutationFn: async (d: Pair & { status: LinkStatus }) => (await (await request('POST', DECISIONS_URL, { ...d, reason: 'Revisión manual' })).json()) as Proposal,
    onSuccess: done => change(list => [...list.filter(p => p.id !== done.id), done]),                           // it may be what a club had proposed, in the list or not yet
    onError: again,
  })
  const undo = useMutation({ mutationFn: (id: string) => request('DELETE', `${DECISIONS_URL}/${encodeURIComponent(id)}`), onSuccess: (_done, id) => change(list => list.filter(p => p.id !== id)), onError: again })
  return { resolve, decide, undo }
}

/** An analyst proposes the decision of a pair to the administrator of the project. */
export function useProposing(onSent: () => void) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (d: Pair & { status: LinkStatus; reason: string }) => request('POST', PROPOSALS_URL, d),
    onSuccess: () => { onSent(); void client.invalidateQueries({ queryKey: PROPOSALS }) },
  })
}
