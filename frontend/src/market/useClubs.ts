// The clubs with access to Talent and their people (#1395), through `/api/talent` only: the administrator of the project opens the clubs (`clubs`), the one of a club gives its people access (`members`, `invitations`).
// After every change the list is read again, also when it failed: somebody else may have changed it.
import { useMutation, useQuery, useQueryClient, type QueryKey } from '@tanstack/react-query'
import { NOT_SAVED, readAgain, request, SESSION_OVER, statusOf } from './staffApi'

export type Role = 'lector' | 'analista' | 'admin'
/** Nobody has used it. `expired` is said by the server: the clock of this device may be wrong. */
export interface Invitation { id: string; email: string; role: Role; expiresSec: number; expired: boolean }
export interface Member { personId: string; email: string; name: string | null; role: Role }
export interface People { members: Member[]; invitations: Invitation[] }
/** `access`: somebody belongs to it or may still come in, so the next publication gives it a key. */
export interface Club { id: string; name: string; members: number; admins: number; access: boolean; invitations: Invitation[] }

const URL_CLUBS = '/api/talent/clubs'
const URL_MEMBERS = '/api/talent/members'
const URL_INVITATIONS = '/api/talent/invitations'
const CLUBS = ['talent-clubs']
const PEOPLE = ['talent-people']
const read = async <T>(url: string) => (await (await request('GET', url)).json()) as T
const at = (url: string, id: string) => `${url}/${encodeURIComponent(id)}`

export const useClubs = () => useQuery({ queryKey: CLUBS, retry: false, staleTime: 0, queryFn: async () => (await read<{ clubs: Club[] }>(URL_CLUBS)).clubs })
export const usePeople = () => useQuery({ queryKey: PEOPLE, retry: false, staleTime: 0, queryFn: () => read<People>(URL_MEMBERS) })

/** A change of the list `key`: it is not over until the list has been read again, so what it says and what the button says go together. */
function useChange<V, R = unknown>(key: QueryKey, change: (value: V) => Promise<R>) {
  const client = useQueryClient()
  return useMutation({ mutationFn: change, onSettled: () => readAgain(client, key) })
}
const invitation = async (url: string, body: unknown) => (await (await request('POST', url, body)).json()) as Invitation

/** What the administrator of the project does. */
export const useOpenClub = () => useChange(CLUBS, async (club: { name: string; adminEmail: string }) => (await (await request('POST', URL_CLUBS, club)).json()) as { id: string; name: string; invitation: Invitation })
export const useInviteAdmin = (clubId: string) => useChange(CLUBS, (email: string) => invitation(`${at(URL_CLUBS, clubId)}/invitations`, { email }))
export const useWithdrawAdmin = (clubId: string) => useChange(CLUBS, (id: string) => request('DELETE', at(`${at(URL_CLUBS, clubId)}/invitations`, id)))

/** What the administrator of a club does. */
export const useInvite = () => useChange(PEOPLE, (who: { email: string; role: Role }) => invitation(URL_INVITATIONS, who))
export const useWithdraw = () => useChange(PEOPLE, (id: string) => request('DELETE', at(URL_INVITATIONS, id)))
export const useChangeRole = () => useChange(PEOPLE, ({ personId, role }: { personId: string; role: Role }) => request('PATCH', at(URL_MEMBERS, personId), { role }))
export const useRemove = () => useChange(PEOPLE, (personId: string) => request('DELETE', at(URL_MEMBERS, personId)))

/** Why it was not done, in words; `conflict` is what a 409 means there and `invalid` what there is to look at after a 400. */
export function problemOf(error: unknown, conflict = NOT_SAVED, invalid = 'Revisa el correo: no parece una dirección válida.'): string | null {
  if (!error) return null
  switch (statusOf(error)) {
    case 400: return invalid
    case 401: return SESSION_OVER
    case 403: return 'Tu cuenta ya no puede hacer esto.'
    case 404: return 'Eso ya había cambiado. Revisa la lista.'
    case 409: return conflict
    case 429: return 'Demasiadas invitaciones seguidas. Prueba de nuevo dentro de una hora.'
    default: return NOT_SAVED
  }
}
