// session → person → membership → role (#985, invariants 1, 2 and 4 of the report of #895). The club and the role are what the STORE says on every request, never the cookie's or the request's:
// removing someone from a club takes effect on their next request. No session is 401; a person nobody invited, with no club or without the role is 403 (never a 404 that tells it exists).
import { verifySession } from './session.js'

export type Role = 'lector' | 'analista' | 'admin'
export const ROLE_ORDER: Role[] = ['lector', 'analista', 'admin']
export interface StoredPerson { id: string; projectAdmin: boolean; membership: { clubId: string; role: Role } | null }
/** What the store (#986) must answer: the person of a ``sub`` with their membership, read from the database on every call. */
export interface AccessStore { findPerson(sub: string): Promise<StoredPerson | null> }
export interface Need { role?: Role; projectAdmin?: boolean }
export type Access = { status: 401 } | { status: 403 } | { status: 200; personId: string; clubId: string | null; role: Role | null; projectAdmin: boolean }

export async function resolveAccess(sessionToken: string | undefined, secret: string, store: AccessStore, nowSec: number, need: Need = {}): Promise<Access> {
  const session = await verifySession(sessionToken, secret, nowSec)
  if (!session) return { status: 401 }
  const person = await store.findPerson(session.sub)
  if (!person) return { status: 403 }
  if (need.projectAdmin && !person.projectAdmin) return { status: 403 }
  const { membership } = person
  if (!person.projectAdmin) {
    if (!membership) return { status: 403 }
    if (need.role && ROLE_ORDER.indexOf(membership.role) < ROLE_ORDER.indexOf(need.role)) return { status: 403 }
  }
  return { status: 200, personId: person.id, clubId: membership?.clubId ?? null, role: membership?.role ?? null, projectAdmin: person.projectAdmin }
}
