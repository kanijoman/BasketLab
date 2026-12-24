// The session of the staff as the web sees it (#988): what `/api/talent/session` says, or that there are no routes (a host with no functions or no configuration). Shared by the header and the pages that write.
import { useQuery } from '@tanstack/react-query'

export type SessionState =
  | { status: 'unavailable' }
  | { status: 'anonymous' }
  | { status: 'no-access' }
  | { status: 'in'; personId: string; clubName: string | null; label: string; role: string | null; projectAdmin: boolean }

export const ROLE_NAME: Record<string, string> = { lector: 'Lector', analista: 'Analista', admin: 'Administrador' }
const SESSION_KEY = ['talent-session']

export async function readSession(): Promise<SessionState> {
  try {
    const response = await fetch('/api/talent/session', { credentials: 'same-origin' })
    if (response.status === 401) return { status: 'anonymous' }
    if (response.status === 403) return { status: 'no-access' }
    if (!response.ok || !(response.headers.get('content-type') ?? '').includes('json')) return { status: 'unavailable' }
    const body = (await response.json()) as { personId?: string; clubName?: string | null; role?: string | null; projectAdmin?: boolean }
    const [projectAdmin, clubName] = [Boolean(body.projectAdmin), body.clubName ?? null]
    const who = { status: 'in' as const, personId: body.personId ?? '', clubName, projectAdmin }
    if (projectAdmin && !clubName) return { ...who, label: 'Administrador del proyecto', role: null }
    return { ...who, label: `${clubName ?? 'Sin club'} · ${ROLE_NAME[body.role ?? ''] ?? 'Lector'}`, role: body.role ?? null }
  } catch {
    return { status: 'unavailable' }
  }
}

export function useTalentSession(): SessionState | undefined {
  return useQuery({ queryKey: SESSION_KEY, queryFn: readSession, staleTime: 60_000, retry: false }).data
}

/** Who writes proposals: an analyst or a club admin (the administrator of the project moderates instead). */
export const canPropose = (s: SessionState | undefined): boolean => s?.status === 'in' && !s.projectAdmin && (s.role === 'analista' || s.role === 'admin')
export const canModerate = (s: SessionState | undefined): boolean => s?.status === 'in' && s.projectAdmin
/** Who says who enters with a club (#1395): its administrator, or the one of the project when they belong to one, as in the server. */
export const canManageClub = (s: SessionState | undefined): boolean => s?.status === 'in' && s.clubName !== null && (s.role === 'admin' || s.projectAdmin)
