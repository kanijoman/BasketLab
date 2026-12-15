// @vitest-environment node
import { beforeEach, describe, expect, it } from 'vitest'
import { makeWorld, type World } from '../../test/talentWorld'

/** The routes of the proposals of identity links (#980) and their moderation (#898), with the permissions of the matrix of #895. */
interface Person { sub: string; email: string; name?: string }
const ana: Person = { sub: 'g-ana', email: 'ana@gmail.com', name: 'Ana' }
const bea: Person = { sub: 'g-bea', email: 'bea@gmail.com', name: 'Bea' }
const owner = { sub: 'g-owner', email: 'owner@basketlab.es', name: 'Owner', hd: 'basketlab.es' }
const proposal = { source: 'fbcyl', external: 'fbcyl:uuid-1', feb: 'feb:101', status: 'linked', reason: 'mismo club y año de nacimiento' }

let w: World
beforeEach(async () => { w = await makeWorld() })

async function joined(who: Person, clubName: string, role: 'lector' | 'analista' | 'admin' = 'analista') {
  const club = (await w.store.listClubs()).find(c => c.name === clubName) ?? (await w.store.createClub(clubName))
  await w.store.invite(club.id, who.email, role, w.clock.now - 10)
  return ((await w.signIn(who)).cookie ?? '')
}
interface Body { proposals: Array<{ id: string; aliases?: string[] }>; format?: number; decisions?: unknown[] }
const body = async (r: Response) => (await r.json()) as Body
const propose = (cookie: string, over: Record<string, unknown> = {}) => w.call('POST', '/api/talent/link-proposals', { cookie, body: { ...proposal, ...over } })

describe('proposals of identity links (#980)', () => {
  it('an analyst proposes; the club lists it with the proposer, and the lector may not propose or list', async () => {
    const cookie = await joined(ana, 'Club A')
    expect((await propose(cookie)).status).toBe(201)
    const listed = await body(await w.call('GET', '/api/talent/link-proposals', { cookie }))
    expect(listed.proposals).toEqual([expect.objectContaining({ ...proposal, state: 'pending', proposedBy: 'ana@gmail.com', clubName: 'Club A' })])
    const lector = await joined({ sub: 'g-l', email: 'l@gmail.com' }, 'Club A', 'lector')
    expect((await propose(lector)).status).toBe(403)
    expect((await w.call('GET', '/api/talent/link-proposals', { cookie: lector })).status).toBe(403)
  })

  it('no session is 401, the same proposal twice is 409 and an invalid one is 400 (unknown source, status or FEB id, no reason)', async () => {
    expect((await propose('')).status).toBe(401)
    const cookie = await joined(ana, 'Club A')
    expect((await propose(cookie)).status).toBe(201)
    expect((await propose(cookie)).status).toBe(409)
    for (const bad of [{ source: 'nba' }, { status: 'maybe' }, { feb: 'fbcyl:101' }, { feb: 'feb:' }, { reason: '  ' }, { external: '' }, { reason: 'x'.repeat(501) }]) expect((await propose(cookie, bad)).status, JSON.stringify(bad)).toBe(400)
  })

  it('a proposal may acknowledge the FEB aliases the queue showed (#1370); anything else is invalid', async () => {
    const cookie = await joined(ana, 'Club A')
    expect((await propose(cookie, { aliases: ['feb:4', 'feb:9'] })).status).toBe(201)
    const listed = await body(await w.call('GET', '/api/talent/link-proposals', { cookie }))
    expect(listed.proposals[0]).toMatchObject({ aliases: ['feb:4', 'feb:9'] })
    expect((await propose(cookie, { external: 'fbcyl:many', aliases: Array.from({ length: 30 }, (_, i) => `feb:${i}`) })).status).toBe(201)     // a big group of ids is the queue's list, not an error
    for (const bad of [{ aliases: 'feb:4' }, { aliases: ['fbcyl:4'] }, { aliases: [4] }, { aliases: Array.from({ length: 101 }, (_, i) => `feb:${i}`) }]) {
      expect((await propose(cookie, { ...bad, external: `fbcyl:${JSON.stringify(bad).length}` })).status, JSON.stringify(bad)).toBe(400)
    }
  })

  it('the club comes from the session: a club id in the body is ignored and a club never sees the proposals of another', async () => {
    const a = await joined(ana, 'Club A')
    const b = await joined(bea, 'Club B')
    const clubB = (await w.store.listClubs()).find(c => c.name === 'Club B')!
    await propose(a, { clubId: clubB.id })
    expect((await body(await w.call('GET', '/api/talent/link-proposals', { cookie: b }))).proposals).toEqual([])
    expect((await body(await w.call('GET', '/api/talent/link-proposals', { cookie: a }))).proposals).toHaveLength(1)
  })

  it('a write from another origin is refused', async () => {
    const cookie = await joined(ana, 'Club A')
    expect((await w.call('POST', '/api/talent/link-proposals', { cookie, body: proposal, origin: 'https://evil.example' })).status).toBe(403)
  })
})

describe('moderation of the proposals (#898)', () => {
  it('only the administrator of the project sees every club\'s pending proposals and applies them; the analyst and the club admin cannot', async () => {
    const a = await joined(ana, 'Club A', 'admin')
    await propose(a)
    const root = ((await w.signIn(owner)).cookie ?? '')
    const pending = (await body(await w.call('GET', '/api/talent/link-proposals', { cookie: root }))).proposals
    expect(pending).toHaveLength(1)
    const url = `/api/talent/link-proposals/${pending[0].id}`
    expect((await w.call('PATCH', url, { cookie: a, body: { state: 'applied' } })).status).toBe(403)
    expect((await w.call('PATCH', url, { cookie: root, body: { state: 'maybe' } })).status).toBe(400)
    expect((await w.call('PATCH', url, { cookie: root, body: { state: 'applied' } })).status).toBe(200)
    expect((await w.call('PATCH', url, { cookie: root, body: { state: 'applied' } })).status).toBe(404)          // already resolved
    expect((await body(await w.call('GET', '/api/talent/link-proposals', { cookie: root }))).proposals).toEqual([])
  })

  it('an applied proposal that the pipeline would refuse is a 409', async () => {
    const a = await joined(ana, 'Club A')
    const b = await joined(bea, 'Club B')
    await propose(a)
    await propose(b, { feb: 'feb:102' })
    const root = ((await w.signIn(owner)).cookie ?? '')
    const [first, second] = (await body(await w.call('GET', '/api/talent/link-proposals', { cookie: root }))).proposals
    expect((await w.call('PATCH', `/api/talent/link-proposals/${first.id}`, { cookie: root, body: { state: 'applied' } })).status).toBe(200)
    expect((await w.call('PATCH', `/api/talent/link-proposals/${second.id}`, { cookie: root, body: { state: 'applied' } })).status).toBe(409)
  })

  it('the applied decisions come out as the links.json the pipeline reads, for the administrator of the project only', async () => {
    const a = await joined(ana, 'Club A')
    await propose(a)
    const root = ((await w.signIn(owner)).cookie ?? '')
    const id = (await body(await w.call('GET', '/api/talent/link-proposals', { cookie: root }))).proposals[0].id
    await w.call('PATCH', `/api/talent/link-proposals/${id}`, { cookie: root, body: { state: 'applied' } })
    expect(await body(await w.call('GET', '/api/talent/link-decisions', { cookie: root }))).toEqual({ format: 1, decisions: [{ source: 'fbcyl', external: 'fbcyl:uuid-1', feb: 'feb:101', status: 'linked', reason: proposal.reason, by: 'Club A' }] })
    expect((await w.call('GET', '/api/talent/link-decisions', { cookie: a })).status).toBe(403)
    expect((await w.call('GET', '/api/talent/link-decisions')).status).toBe(401)
  })
})
