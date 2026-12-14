// @vitest-environment node
import { describe, expect, it } from 'vitest'
import { resolveAccess, type AccessStore, type Role } from './access'
import { acceptInvitation, INVITATION_TTL_SECONDS } from './invitation'
import { signSession } from './session'

const SECRET = 'a-secret-of-at-least-32-characters-long!!'
const NOW = 1_800_000_000

// a store that answers from memory and counts the questions: the membership is read on EVERY request (invariant 4)
function store(people: Record<string, { id: string; projectAdmin?: boolean; membership?: { clubId: string; role: Role } | null }>): AccessStore & { asked: number } {
  const out = { asked: 0, async findPerson(sub: string) { out.asked += 1; const p = people[sub]; return p ? { id: p.id, projectAdmin: !!p.projectAdmin, membership: p.membership ?? null } : null } }
  return out
}

describe('session → person → membership → role (#985)', () => {
  it('without a session, or with a broken one, it is 401', async () => {
    const s = store({})
    expect(await resolveAccess(undefined, SECRET, s, NOW)).toEqual({ status: 401 })
    expect(await resolveAccess('garbage', SECRET, s, NOW)).toEqual({ status: 401 })
    expect(s.asked).toBe(0)                                                                                  // nothing is asked of the store for a session that is not one
  })

  it('a valid session of someone nobody invited, or with no club, is 403 (never 404)', async () => {
    const token = await signSession('sub-1', SECRET, NOW)
    expect(await resolveAccess(token, SECRET, store({}), NOW)).toEqual({ status: 403 })
    expect(await resolveAccess(token, SECRET, store({ 'sub-1': { id: 'p1' } }), NOW)).toEqual({ status: 403 })
  })

  it('the club comes from the membership the store says, not from the session', async () => {
    const token = await signSession('sub-1', SECRET, NOW)
    const access = await resolveAccess(token, SECRET, store({ 'sub-1': { id: 'p1', membership: { clubId: 'club-a', role: 'analista' } } }), NOW + 60)
    expect(access).toEqual({ status: 200, personId: 'p1', clubId: 'club-a', role: 'analista', projectAdmin: false })
  })

  it('a person removed from the club loses access on the next request, with the same cookie', async () => {
    const token = await signSession('sub-1', SECRET, NOW)
    const people: Record<string, { id: string; membership: { clubId: string; role: Role } | null }> = { 'sub-1': { id: 'p1', membership: { clubId: 'club-a', role: 'lector' } } }
    const s = store(people)
    expect((await resolveAccess(token, SECRET, s, NOW + 5)).status).toBe(200)
    people['sub-1'].membership = null
    expect((await resolveAccess(token, SECRET, s, NOW + 6)).status).toBe(403)
    expect(s.asked).toBe(2)
  })

  it.each([
    ['lector', 'lector', 200], ['lector', 'analista', 403], ['analista', 'analista', 200], ['analista', 'admin', 403], ['admin', 'analista', 200], ['admin', 'admin', 200],
  ] as Array<[Role, Role, number]>)('a %s asking for %s gets %i', async (has, need, status) => {
    const token = await signSession('sub-1', SECRET, NOW)
    const s = store({ 'sub-1': { id: 'p1', membership: { clubId: 'club-a', role: has } } })
    expect((await resolveAccess(token, SECRET, s, NOW, { role: need })).status).toBe(status)
  })

  it('what only the administrator of the project does is 403 for a club admin, and the project admin does it without a club', async () => {
    const token = await signSession('sub-1', SECRET, NOW)
    const clubAdmin = store({ 'sub-1': { id: 'p1', membership: { clubId: 'club-a', role: 'admin' } } })
    expect((await resolveAccess(token, SECRET, clubAdmin, NOW, { projectAdmin: true })).status).toBe(403)
    const owner = store({ 'sub-1': { id: 'p1', projectAdmin: true } })
    expect(await resolveAccess(token, SECRET, owner, NOW, { projectAdmin: true })).toEqual({ status: 200, personId: 'p1', clubId: null, role: null, projectAdmin: true })
    expect((await resolveAccess(token, SECRET, owner, NOW, { role: 'admin' })).status).toBe(200)           // the project admin passes any role of a club it is asked about
  })
})

describe('the invitation (#985)', () => {
  const invitation = { email: 'ana@club.es', clubId: 'club-a', role: 'analista' as Role, createdSec: NOW }

  it('it serves the email it was sent to (any case) and gives its club and role', () => {
    expect(acceptInvitation(invitation, { email: ' Ana@Club.ES ' }, NOW + 60)).toEqual({ ok: true, clubId: 'club-a', role: 'analista' })
  })

  it('another email, an expired one (7 days) and a used one are refused', () => {
    expect(acceptInvitation(invitation, { email: 'bea@club.es' }, NOW)).toEqual({ ok: false, reason: 'email' })
    expect(acceptInvitation(invitation, { email: 'ana@club.es' }, NOW + INVITATION_TTL_SECONDS)).toEqual({ ok: false, reason: 'expired' })
    expect(acceptInvitation(invitation, { email: 'ana@club.es' }, NOW + INVITATION_TTL_SECONDS - 1).ok).toBe(true)
    expect(acceptInvitation({ ...invitation, usedSec: NOW + 5 }, { email: 'ana@club.es' }, NOW + 10)).toEqual({ ok: false, reason: 'used' })
  })
})
