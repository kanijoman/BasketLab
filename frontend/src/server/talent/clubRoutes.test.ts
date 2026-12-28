// @vitest-environment node
import { beforeEach, describe, expect, it } from 'vitest'
import { makeWorld, type World } from '../../test/talentWorld'

/** The clubs and their people through the routes (#1395): what the two pages do, with the real store in memory. */
const DAY = 24 * 3600
const owner = { sub: 'g-owner', email: 'owner@basketlab.es', name: 'Owner', hd: 'basketlab.es' }
const ana = { sub: 'g-ana', email: 'ana@gmail.com', name: 'Ana' }
const bea = { sub: 'g-bea', email: 'bea@gmail.com', name: 'Bea' }

interface Invited { id: string; email: string; role: string; expiresSec: number; expired: boolean }
interface ClubRow { id: string; name: string; members: number; admins: number; access: boolean; invitations: Invited[] }

let w: World
beforeEach(async () => { w = await makeWorld() })

const project = async () => (await w.signIn(owner)).cookie ?? ''
async function adminOf(clubName: string, who = ana) {
  const club = (await w.store.listClubs()).find(c => c.name === clubName) ?? (await w.store.createClub(clubName))
  await w.store.invite(club.id, who.email, 'admin', w.clock.now)
  return { club, cookie: (await w.signIn(who)).cookie ?? '' }
}
const read = async <T>(cookie: string, path: string) => (await (await w.call('GET', path, { cookie })).json()) as T
const clubsOf = async (cookie: string) => (await read<{ clubs: ClubRow[] }>(cookie, '/api/talent/clubs')).clubs
const peopleOf = (cookie: string) => read<{ members: Array<{ personId: string; email: string }>; invitations: Invited[] }>(cookie, '/api/talent/members')
const invite = (cookie: string, email: string, role = 'lector') => w.call('POST', '/api/talent/invitations', { cookie, body: { email, role } })
const roleOf = async (sub: string) => (await w.store.findPerson(sub))?.membership ?? null

describe('the administrator of the project and the clubs (#1395)', () => {
  it('creates a club with its first administrator invited, and the answer says until when; the list has it from then on', async () => {
    const cookie = await project()
    const response = await w.call('POST', '/api/talent/clubs', { cookie, body: { name: ' Club C ', adminEmail: ' Ana@Gmail.com ' } })
    expect(response.status).toBe(201)
    const made = (await response.json()) as { id: string; name: string; invitation: Invited }
    expect(made).toEqual({ id: expect.any(String), name: 'Club C', invitation: { id: expect.any(String), email: 'ana@gmail.com', role: 'admin', expiresSec: w.clock.now + 7 * DAY, expired: false } })
    expect(await clubsOf(cookie)).toEqual([{ id: made.id, name: 'Club C', members: 0, admins: 0, access: true, invitations: [made.invitation] }])
    await w.signIn(ana)
    expect(await clubsOf(cookie)).toEqual([{ id: made.id, name: 'Club C', members: 1, admins: 1, access: true, invitations: [] }])
  })

  it('a club that already has that name is not created again (a repeated request): 409, and nobody else is invited', async () => {
    const cookie = await project()
    await w.call('POST', '/api/talent/clubs', { cookie, body: { name: 'Club C', adminEmail: ana.email } })
    const again = await w.call('POST', '/api/talent/clubs', { cookie, body: { name: 'club c ', adminEmail: bea.email } })
    expect([again.status, await again.json()]).toEqual([409, { error: 'exists' }])
    expect((await clubsOf(cookie)).map(c => c.invitations.map(i => i.email))).toEqual([['ana@gmail.com']])
  })

  it('the list counts the people of each club, has only the invitations to administrators, and says which club has no access left', async () => {
    const { club: a } = await adminOf('Club A')
    await w.store.invite(a.id, bea.email, 'analista', w.clock.now)
    await w.signIn(bea)
    await w.store.invite(a.id, 'carla@gmail.com', 'lector', w.clock.now)                                    // the club's business: not shown to the project
    await w.store.createClub('Club B')
    const c = await w.store.createClub('Club C')
    await w.store.invite(c.id, 'dora@gmail.com', 'lector', w.clock.now)                                     // nobody has come, but somebody may: the publication gives it a key (`clubsWithAccess`)
    const clubs = await clubsOf(await project())
    expect(clubs.map(x => [x.name, x.members, x.admins, x.access, x.invitations.length])).toEqual([['Club A', 2, 1, true, 0], ['Club B', 0, 0, false, 0], ['Club C', 0, 0, true, 0]])
    expect(clubs.filter(x => x.access).map(x => x.id).sort()).toEqual(await w.store.clubsWithAccess())
  })

  it('invites another administrator to a club that exists (the first one never came, or the email was wrong), always as administrator', async () => {
    const cookie = await project()
    const club = await w.store.createClub('Club A')
    const response = await w.call('POST', `/api/talent/clubs/${club.id}/invitations`, { cookie, body: { email: bea.email, role: 'lector' } })
    expect([response.status, await response.json()]).toEqual([201, { id: expect.any(String), email: 'bea@gmail.com', role: 'admin', expiresSec: w.clock.now + 7 * DAY, expired: false }])
    await w.signIn(bea)
    expect(await roleOf(bea.sub)).toEqual({ clubId: club.id, role: 'admin' })
  })

  it('an invitation to the wrong email is withdrawn, and that email does not get in; it can be done once', async () => {
    const cookie = await project()
    const { id, invitation } = (await (await w.call('POST', '/api/talent/clubs', { cookie, body: { name: 'Club A', adminEmail: bea.email } })).json()) as { id: string; invitation: Invited }
    const path = `/api/talent/clubs/${id}/invitations/${invitation.id}`
    expect((await w.call('DELETE', path, { cookie })).status).toBe(200)
    expect((await w.signIn(bea)).cookie).toBeNull()
    expect((await w.call('DELETE', path, { cookie })).status).toBe(404)
    expect(await clubsOf(cookie)).toMatchObject([{ name: 'Club A', access: false }])
  })

  it.each([
    ['GET', '/api/talent/clubs', undefined],
    ['POST', '/api/talent/clubs', { name: 'Club Z', adminEmail: 'z@gmail.com' }],
    ['POST', '/api/talent/clubs/:club/invitations', { email: 'z@gmail.com' }],
    ['DELETE', '/api/talent/clubs/:club/invitations/:invitation', undefined],
  ])('%s %s is only theirs: the administrator of a club gets a 403 even for their own club, and who has no session a 401', async (method, path, body) => {
    const { club, cookie } = await adminOf('Club A')
    const pending = await w.store.invite(club.id, bea.email, 'admin', w.clock.now)
    const url = path.replace(':club', club.id).replace(':invitation', pending.ok ? pending.invitation.id : '')
    expect((await w.call(method, url, { cookie, body })).status).toBe(403)
    expect((await w.call(method, url, { body })).status).toBe(401)
    expect([(await w.store.listClubs()).length, (await w.store.listInvitations(club.id, w.clock.now)).length]).toEqual([1, 1])
  })

  it('a club that does not exist is a 404, a bad email a 400, another method a 405 and a longer path a 404', async () => {
    const cookie = await project()
    const club = await w.store.createClub('Club A')
    const ask = async (method: string, path: string, body?: unknown) => (await w.call(method, `/api/talent/clubs${path}`, { cookie, body })).status
    expect(await ask('POST', '/nobody/invitations', { email: bea.email })).toBe(404)
    expect(await ask('POST', `/${club.id}/invitations`, { email: 'not-an-email' })).toBe(400)
    expect(await ask('PATCH', `/${club.id}/invitations`)).toBe(405)
    expect(await ask('DELETE', `/${club.id}`)).toBe(404)                                                    // a club is not deleted from here: its decisions would go with it
    expect(await ask('DELETE', `/${club.id}/invitations/x/y`)).toBe(404)
    expect(await w.store.listInvitations(club.id, w.clock.now)).toEqual([])
  })

  it('works the same with the address Vercel rewrites the request to, however deep it is (#1397)', async () => {
    w = await makeWorld({ rewritten: true })
    const cookie = await project()
    const club = await w.store.createClub('Club A')
    const invited = (await (await w.call('POST', `/api/talent/clubs/${club.id}/invitations`, { cookie, body: { email: bea.email } })).json()) as Invited
    expect((await w.call('DELETE', `/api/talent/clubs/${club.id}/invitations/${invited.id}`, { cookie })).status).toBe(200)
  })
})

describe('the administrator of a club and their people (#1395)', () => {
  it('sees who is in and who is invited, only of their club; the invitation says until when', async () => {
    const { cookie } = await adminOf('Club A')
    const { cookie: other } = await adminOf('Club B', bea)
    const made = (await (await invite(cookie, 'Carla@Gmail.com', 'analista')).json()) as Invited
    expect(made).toEqual({ id: expect.any(String), email: 'carla@gmail.com', role: 'analista', expiresSec: w.clock.now + 7 * DAY, expired: false })
    const mine = await peopleOf(cookie)
    expect([mine.members.map(m => m.email), mine.invitations]).toEqual([['ana@gmail.com'], [made]])
    expect((await peopleOf(other)).invitations).toEqual([])
  })

  it('an invitation nobody used in seven days is listed as expired; inviting again renews it, with the role of the last time and never twice', async () => {
    const { cookie } = await adminOf('Club A')
    await invite(cookie, bea.email, 'lector')
    w.clock.now += 7 * DAY
    const { cookie: later } = await w.signIn(ana)
    expect((await peopleOf(later ?? '')).invitations).toMatchObject([{ email: 'bea@gmail.com', role: 'lector', expired: true, expiresSec: w.clock.now }])
    expect((await w.signIn(bea)).cookie).toBeNull()
    await invite(later ?? '', 'BEA@gmail.com', 'analista')
    expect((await peopleOf(later ?? '')).invitations).toMatchObject([{ email: 'bea@gmail.com', role: 'analista', expired: false, expiresSec: w.clock.now + 7 * DAY }])
    await w.signIn(bea)
    expect((await roleOf(bea.sub))?.role).toBe('analista')
    expect((await peopleOf(later ?? '')).invitations).toEqual([])
  })

  it('withdraws an invitation of their club and nobody else\'s: another club\'s is a 404, as if it did not exist, and still works', async () => {
    const { cookie } = await adminOf('Club A')
    const { club: b, cookie: other } = await adminOf('Club B', bea)
    const theirs = (await (await invite(other, 'carla@gmail.com')).json()) as Invited
    const mine = (await (await invite(cookie, 'dora@gmail.com')).json()) as Invited
    expect((await w.call('DELETE', `/api/talent/invitations/${theirs.id}`, { cookie })).status).toBe(404)
    expect((await w.call('DELETE', `/api/talent/invitations/${mine.id}`, { cookie })).status).toBe(200)
    expect((await w.signIn({ sub: 'g-dora', email: 'dora@gmail.com' })).cookie).toBeNull()
    await w.signIn({ sub: 'g-carla', email: 'carla@gmail.com' })
    expect(await roleOf('g-carla')).toEqual({ clubId: b.id, role: 'lector' })
    expect((await w.call('DELETE', `/api/talent/invitations/${theirs.id}`, { cookie: other })).status).toBe(404)         // used: she is a member now, and removing her is another thing
  })

  it('somebody who is already in is not invited again (409); of somebody in another club nothing is said', async () => {
    const { cookie } = await adminOf('Club A')
    await adminOf('Club B', bea)
    const mine = await invite(cookie, 'ANA@gmail.com')
    expect([mine.status, await mine.json()]).toEqual([409, { error: 'member' }])
    expect((await invite(cookie, bea.email)).status).toBe(201)
    expect((await peopleOf(cookie)).invitations.map(i => i.email)).toEqual(['bea@gmail.com'])
  })

  it('who is removed does not come back with an invitation that was left unused', async () => {
    const { cookie } = await adminOf('Club A')
    await invite(cookie, bea.email, 'lector')
    await invite(cookie, bea.email, 'analista')                                                             // she comes in with this one: the other was open for seven days
    await w.signIn(bea)
    const person = (await w.store.findPerson(bea.sub))!.id
    expect((await w.call('DELETE', `/api/talent/members/${person}`, { cookie })).status).toBe(200)
    expect((await w.signIn(bea)).cookie).toBeNull()
    expect(await roleOf(bea.sub)).toBeNull()
  })

  it.each(['lector', 'analista'] as const)('a %s neither sees the people nor withdraws an invitation', async role => {
    const { club } = await adminOf('Club A')
    await w.store.invite(club.id, bea.email, role, w.clock.now)
    const { cookie } = await w.signIn(bea)
    const pending = await w.store.invite(club.id, 'carla@gmail.com', 'lector', w.clock.now)
    expect((await w.call('GET', '/api/talent/members', { cookie: cookie ?? '' })).status).toBe(403)
    expect((await w.call('DELETE', `/api/talent/invitations/${pending.ok ? pending.invitation.id : ''}`, { cookie: cookie ?? '' })).status).toBe(403)
    expect(await w.store.listInvitations(club.id, w.clock.now)).toHaveLength(1)
  })
})
