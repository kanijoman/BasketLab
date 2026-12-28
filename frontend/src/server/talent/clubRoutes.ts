// The routes of the clubs and their people (#1395, split from ``routes.ts``; the guards come from it). ``clubs/*`` is the administrator of the project's: the clubs, and who administers each. ``members/*`` and
// ``invitations/*`` are the administrator of a club's, and the club is always the one of the session: whatever the request names, another club is a 404, the same answer as for nobody.
import { ROLE_ORDER, type Role } from '../auth/access.js'
import { json, readBody } from './http.js'
import type { Guards } from './linkRoutes.js'
import type { TalentDeps } from './routes.js'

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/
const MAX_NAME = 100
const isRole = (value: unknown): value is Role => typeof value === 'string' && (ROLE_ORDER as string[]).includes(value)
const emailIn = (value: unknown): string | null => (typeof value === 'string' && EMAIL.test(value.trim()) ? value.trim() : null)

const invalid = () => json(400, { error: 'invalid' })
const notFound = () => json(404, { error: 'not_found' })
const method = () => json(405, { error: 'method' })
const done = (ok: boolean) => (ok ? json(200, { ok: true }) : notFound())

/** An invitation made is answered as the list has it: the page says until when it lasts without reading it again. */
async function invited(deps: TalentDeps, clubId: string, email: string, role: Role): Promise<Response> {
  const made = await deps.store.invite(clubId, email, role, deps.now())
  return made.ok ? json(201, made.invitation) : json(409, { error: made.reason })
}

/** ``clubs``: GET lists them, POST creates one and invites its first administrator. ``clubs/<id>/invitations``: POST invites another one; DELETE ``…/<id>`` withdraws an invitation nobody has used. */
export async function clubs(request: Request, deps: TalentDeps, guards: Guards, [clubId, what, invitationId, ...rest]: string[]): Promise<Response> {
  const access = await guards.authorize(request, deps, { projectAdmin: true })
  if (access instanceof Response) return access
  if (!clubId) {
    if (request.method === 'GET') return json(200, { clubs: await deps.store.clubsOverview(deps.now()) })
    return request.method === 'POST' ? create(request, deps) : method()
  }
  if (what !== 'invitations' || rest.length || !(await deps.store.getClub(clubId))) return notFound()
  if (invitationId) return request.method === 'DELETE' ? done(await deps.store.withdrawInvitation(clubId, invitationId)) : method()
  if (request.method !== 'POST') return method()
  const email = emailIn((await readBody(request))?.email)
  return email ? invited(deps, clubId, email, 'admin') : invalid()
}

async function create(request: Request, deps: TalentDeps): Promise<Response> {
  const body = await readBody(request)
  const [name, email] = [typeof body?.name === 'string' ? body.name.trim() : '', emailIn(body?.adminEmail)]
  if (!name || name.length > MAX_NAME || !email) return invalid()
  const made = await deps.store.openClub(name, email, deps.now())
  return made.ok ? json(201, { ...made.club, invitation: made.invitation }) : json(409, { error: made.reason })
}

/** ``members``: who is in the club and who is invited to it. ``members/<id>``: PATCH changes the role, DELETE removes; nobody does it to themselves, or the club could be left without an administrator. */
export async function members(request: Request, deps: TalentDeps, guards: Guards, personId?: string): Promise<Response> {
  const access = await guards.ofClub(request, deps, 'admin')
  if (access instanceof Response) return access
  const { clubId } = access
  if (!personId) return json(200, { members: await deps.store.listMembers(clubId), invitations: await deps.store.listInvitations(clubId, deps.now()) })
  if (personId === access.personId) return json(409, { error: 'self' })
  if (request.method === 'DELETE') return done(await deps.store.removeMember(clubId, personId))
  const role = (await readBody(request))?.role
  return isRole(role) ? done(await deps.store.changeRole(clubId, personId, role)) : invalid()
}

/** ``invitations``: POST invites to the club with a role; DELETE ``invitations/<id>`` withdraws one nobody has used. */
export async function invitations(request: Request, deps: TalentDeps, guards: Guards, id?: string): Promise<Response> {
  const access = await guards.ofClub(request, deps, 'admin')
  if (access instanceof Response) return access
  if (id) return done(await deps.store.withdrawInvitation(access.clubId, id))
  const body = await readBody(request)
  const email = emailIn(body?.email)
  return email && isRole(body?.role) ? invited(deps, access.clubId, email, body.role) : invalid()
}
