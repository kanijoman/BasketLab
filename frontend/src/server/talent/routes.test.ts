// @vitest-environment node
import { beforeEach, describe, expect, it } from 'vitest'
import { makeWorld, MASTER_KEY, ORIGIN, setCookie, type World } from '../../test/talentWorld'
import { scopeKey } from './readerKey'

interface Person { sub: string; email: string; name?: string }
const ana: Person = { sub: 'g-ana', email: 'ana@gmail.com', name: 'Ana' }
const bea: Person = { sub: 'g-bea', email: 'bea@gmail.com', name: 'Bea' }
const owner = { sub: 'g-owner', email: 'owner@basketlab.es', name: 'Owner', hd: 'basketlab.es' }

let w: World
beforeEach(async () => { w = await makeWorld() })

async function joined(who: Person, clubName: string, role: 'lector' | 'analista' | 'admin' = 'admin') {
  const club = (await w.store.listClubs()).find(c => c.name === clubName) ?? (await w.store.createClub(clubName))
  await w.store.invite(club.id, who.email, role, w.clock.now - 10)
  const { cookie } = await w.signIn(who)
  return { club, cookie: cookie ?? '' }
}
const json = async (r: Response) => r.json() as Promise<Record<string, unknown>>

describe('the Talent routes (#987)', () => {
  it('with no configuration every route is a 404, as if it did not exist (the project of Analytics shares the folder)', async () => {
    const off = await makeWorld({ configured: false })
    for (const [method, path] of [['GET', '/api/talent/login'], ['GET', '/api/talent/session'], ['POST', '/api/talent/logout'], ['GET', '/api/talent/members']]) expect((await off.call(method, path)).status).toBe(404)
  })

  it('the login sends to Google with PKCE and keeps the state in a cookie that scripts cannot read', async () => {
    const response = await w.call('GET', '/api/talent/login')
    expect(response.status).toBe(302)
    const location = new URL(response.headers.get('location') ?? '')
    expect(location.origin).toBe('https://accounts.google.com')
    expect(location.searchParams.get('redirect_uri')).toBe(`${ORIGIN}/api/talent/callback`)
    const line = response.headers.getSetCookie().find(c => c.startsWith('bl_login='))
    expect(line).toMatch(/HttpOnly/i)
    expect(line).toMatch(/Secure/i)
    expect(line).toMatch(/SameSite=Lax/i)
    expect(line).toMatch(/Path=\/api\/talent/)
  })

  it('an invited person signs in and the session says their club and role; the cookie is HttpOnly and Secure', async () => {
    const club = await w.store.createClub('Club A')
    await w.store.invite(club.id, 'ana@gmail.com', 'analista', w.clock.now)
    const { response, cookie } = await w.signIn(ana)
    expect(response.status).toBe(302)
    expect(response.headers.getSetCookie().find(c => c.startsWith('bl_session='))).toMatch(/HttpOnly.*Secure|Secure.*HttpOnly/i)
    const session = await w.call('GET', '/api/talent/session', { cookie: cookie ?? '' })
    expect(session.status).toBe(200)
    expect(await json(session)).toMatchObject({ clubId: club.id, clubName: 'Club A', role: 'analista', projectAdmin: false })
    expect(setCookie(response, 'bl_login')).toBeNull()                                                       // the login cookie is spent
  })

  it('the first time somebody comes in with their invitation they are sent to the guide, and from then on to the search; the administrator of the project, always to the search (#1378)', async () => {
    const club = await w.store.createClub('Club A')
    await w.store.invite(club.id, ana.email, 'lector', w.clock.now)
    const places = []
    for (const who of [ana, ana, owner, owner]) places.push((await w.signIn(who)).response.headers.get('location'))
    expect(places).toEqual(['/guia', '/', '/', '/'])
  })

  it.each([['the browser asked', false], ['the rewrite of Vercel gives it', true]])('works the same with the address %s: signing in, a route of one segment and one of two (#1397)', async (_name, rewritten) => {
    w = await makeWorld({ rewritten })
    const { club, cookie } = await joined(ana, 'Club A')
    await w.store.invite(club.id, bea.email, 'lector', w.clock.now)
    await w.signIn(bea)
    expect(await json(await w.call('GET', '/api/talent/session', { cookie }))).toMatchObject({ clubId: club.id, role: 'admin' })
    const other = (await w.store.listMembers(club.id)).find(m => m.email === bea.email)!
    expect((await w.call('PATCH', `/api/talent/members/${other.personId}`, { cookie, body: { role: 'analista' } })).status).toBe(200)
    expect((await w.store.listMembers(club.id)).find(m => m.email === bea.email)?.role).toBe('analista')
    expect((await w.call('GET', '/api/talent/', { cookie })).status).toBe(404)
  })

  it.each([
    ['someone nobody invited', { who: ana, over: {} }],
    ['an email Google is not authoritative for', { who: { sub: 'g-x', email: 'x@club.es' }, over: {}, invite: 'x@club.es' }],
    ['a token Google refuses to give (bad code or verifier)', { who: ana, over: { tokenFails: true }, invite: 'ana@gmail.com' }],
    ['an ID token with another nonce (a replayed login)', { who: ana, over: { wrongNonce: true }, invite: 'ana@gmail.com' }],
  ])('%s gets no session and goes back with the reason', async (_name, c: { who: Person; over: { tokenFails?: boolean; wrongNonce?: boolean }; invite?: string }) => {
    if (c.invite) await w.store.invite((await w.store.createClub('Club A')).id, c.invite, 'admin', w.clock.now)
    const { response, cookie } = await w.signIn(c.who, c.over)
    expect(cookie).toBeNull()
    expect(response.headers.get('location')).toBe('/?acceso=denegado')
  })

  it('a callback with a forged state or without the login cookie is refused', async () => {
    const login = await w.call('GET', '/api/talent/login')
    const cookie = setCookie(login, 'bl_login') ?? ''
    expect((await w.call('GET', '/api/talent/callback?code=c&state=forged', { cookie })).headers.get('location')).toBe('/?acceso=denegado')
    expect((await w.call('GET', '/api/talent/callback?code=c&state=x')).headers.get('location')).toBe('/?acceso=denegado')
  })

  it('the administrator of the project (listed in the deploy, with an email Google owns) signs in with no club', async () => {
    const { cookie } = await w.signIn(owner)
    expect(await json(await w.call('GET', '/api/talent/session', { cookie: cookie ?? '' }))).toMatchObject({ clubId: null, role: null, projectAdmin: true })
  })

  it('without a session it is 401, and a person removed from the club is 403 on the next request with the same cookie', async () => {
    expect((await w.call('GET', '/api/talent/session')).status).toBe(401)
    expect((await w.call('GET', '/api/talent/session', { cookie: 'bl_session=garbage' })).status).toBe(401)
    const { club, cookie } = await joined(ana, 'Club A', 'admin')
    expect((await w.call('GET', '/api/talent/members', { cookie })).status).toBe(200)
    await w.store.removeMember(club.id, (await w.store.findPerson('g-ana'))!.id)
    expect((await w.call('GET', '/api/talent/members', { cookie })).status).toBe(403)
  })

  it('a session expires after eight hours', async () => {
    const { cookie } = await joined(ana, 'Club A')
    w.clock.now += 8 * 3600
    expect((await w.call('GET', '/api/talent/session', { cookie })).status).toBe(401)
  })

  it('the members and the invitations are the club admin\'s: a lector or an analyst gets 403', async () => {
    for (const role of ['lector', 'analista'] as const) {
      const { cookie } = await joined({ sub: `g-${role}`, email: `${role}@gmail.com` }, 'Club A', role)
      expect((await w.call('GET', '/api/talent/members', { cookie })).status).toBe(403)
      expect((await w.call('POST', '/api/talent/invitations', { cookie, body: { email: 'new@gmail.com', role: 'lector' } })).status).toBe(403)
    }
  })

  it('the admin invites into THEIR club (a clubId in the body is ignored) and the invited person gets in', async () => {
    const { club, cookie } = await joined(ana, 'Club A')
    const other = await w.store.createClub('Club B')
    const response = await w.call('POST', '/api/talent/invitations', { cookie, body: { email: ' Bea@Gmail.com ', role: 'analista', clubId: other.id } })
    expect(response.status).toBe(201)
    const { cookie: beaCookie } = await w.signIn(bea)
    expect(await json(await w.call('GET', '/api/talent/session', { cookie: beaCookie ?? '' }))).toMatchObject({ clubId: club.id, role: 'analista' })
  })

  it.each([[{ email: 'not-an-email', role: 'lector' }], [{ email: 'a@gmail.com', role: 'boss' }], [{ role: 'lector' }], [{}]])('an invitation like %j is a 400', async body => {
    const { cookie } = await joined(ana, 'Club A')
    expect((await w.call('POST', '/api/talent/invitations', { cookie, body })).status).toBe(400)
  })

  it('what a club admin does to the members never reaches another club (404, the same answer as for nobody)', async () => {
    const { cookie } = await joined(ana, 'Club A')
    await joined(bea, 'Club B')
    const beaId = (await w.store.findPerson('g-bea'))!.id
    expect((await w.call('PATCH', `/api/talent/members/${beaId}`, { cookie, body: { role: 'lector' } })).status).toBe(404)
    expect((await w.call('DELETE', `/api/talent/members/${beaId}`, { cookie })).status).toBe(404)
    expect((await w.call('DELETE', '/api/talent/members/does-not-exist', { cookie })).status).toBe(404)
    expect((await w.store.findPerson('g-bea'))!.membership?.role).toBe('admin')
  })

  it('the admin changes the role of and removes members of their club, but not themselves (the club would be left without admin)', async () => {
    const { cookie } = await joined(ana, 'Club A')
    await w.store.invite((await w.store.listClubs())[0].id, 'bea@gmail.com', 'lector', w.clock.now)
    await w.signIn(bea)
    const [anaId, beaId] = [(await w.store.findPerson('g-ana'))!.id, (await w.store.findPerson('g-bea'))!.id]
    expect((await w.call('PATCH', `/api/talent/members/${beaId}`, { cookie, body: { role: 'analista' } })).status).toBe(200)
    expect((await w.store.findPerson('g-bea'))!.membership?.role).toBe('analista')
    expect((await w.call('PATCH', `/api/talent/members/${beaId}`, { cookie, body: { role: 'boss' } })).status).toBe(400)
    expect((await w.call('PATCH', `/api/talent/members/${anaId}`, { cookie, body: { role: 'lector' } })).status).toBe(409)
    expect((await w.call('DELETE', `/api/talent/members/${anaId}`, { cookie })).status).toBe(409)
    expect((await w.call('DELETE', `/api/talent/members/${beaId}`, { cookie })).status).toBe(200)
    expect((await w.store.findPerson('g-bea'))!.membership).toBeNull()
  })

  it('a club is created, with its first admin invited, only by the administrator of the project', async () => {
    const { cookie: clubAdmin } = await joined(ana, 'Club A')
    expect((await w.call('POST', '/api/talent/clubs', { cookie: clubAdmin, body: { name: 'Club C', adminEmail: 'carla@gmail.com' } })).status).toBe(403)
    const { cookie } = await w.signIn(owner)
    const created = await w.call('POST', '/api/talent/clubs', { cookie: cookie ?? '', body: { name: 'Club C', adminEmail: 'carla@gmail.com' } })
    expect(created.status).toBe(201)
    await w.signIn({ sub: 'g-carla', email: 'carla@gmail.com' })
    expect((await w.store.findPerson('g-carla'))!.membership).toMatchObject({ role: 'admin' })
    expect((await w.call('POST', '/api/talent/clubs', { cookie: cookie ?? '', body: { name: '', adminEmail: 'x@gmail.com' } })).status).toBe(400)
  })

  it('the export of the club is the admin\'s and has only that club', async () => {
    const { cookie } = await joined(ana, 'Club A')
    await joined(bea, 'Club B')
    const dump = JSON.stringify(await json(await w.call('GET', '/api/talent/export', { cookie })))
    expect(dump).toContain('ana@gmail.com')
    expect(dump).not.toContain('bea@gmail.com')
    const { cookie: lector } = await joined({ sub: 'g-l', email: 'l@gmail.com' }, 'Club A', 'lector')
    expect((await w.call('GET', '/api/talent/export', { cookie: lector })).status).toBe(403)
  })

  it('a write from another origin is refused even with the cookie (CSRF); a write with no Origin (curl, server) is not a browser and is let through', async () => {
    const { cookie } = await joined(ana, 'Club A')
    const body = { email: 'z@gmail.com', role: 'lector' }
    expect((await w.call('POST', '/api/talent/invitations', { cookie, body, origin: 'https://evil.example' })).status).toBe(403)
    expect((await w.call('POST', '/api/talent/invitations', { cookie, body, origin: null })).status).toBe(201)
  })

  it('the logout clears the cookie; an unknown route is 404 and a wrong method 405', async () => {
    const { cookie } = await joined(ana, 'Club A')
    const out = await w.call('POST', '/api/talent/logout', { cookie })
    expect(out.status).toBe(200)
    expect(out.headers.getSetCookie().find(c => c.startsWith('bl_session='))).toMatch(/Max-Age=0/i)
    expect((await w.call('GET', '/api/talent/nothing')).status).toBe(404)
    expect((await w.call('POST', '/api/talent/session', { cookie })).status).toBe(405)
  })
})

describe('the key a club reads Talent with (#1375)', () => {
  const ask = (cookie?: string, path = '/api/talent/key') => w.call('GET', path, cookie === undefined ? {} : { cookie })

  it.each(['lector', 'analista', 'admin'] as const)('a member (%s) gets the one of THEIR club, whatever club the request names, and nothing on the way keeps it', async role => {
    const other = await w.store.createClub('Club B')
    const { club, cookie } = await joined(ana, 'Club A', role)
    const response = await ask(cookie, `/api/talent/key?clubId=${other.id}`)
    expect(response.status).toBe(200)
    expect(response.headers.get('cache-control')).toBe('no-store')
    expect(await json(response)).toEqual({ scope: `club:${club.id}`, key: await scopeKey(MASTER_KEY, `club:${club.id}`) })
  })

  it('two clubs have two keys, and the administrator of the project reads as the project', async () => {
    const [a, b] = [await joined(ana, 'Club A'), await joined(bea, 'Club B')]
    const { cookie } = await w.signIn(owner)
    const keys = await Promise.all([a.cookie, b.cookie, cookie ?? ''].map(async c => (await json(await ask(c)))))
    expect(new Set(keys.map(k => k.key)).size).toBe(3)
    expect(keys[2].scope).toBe('proyecto')
  })

  it('without a session it is a 401; someone removed from the club gets no key on the next request', async () => {
    expect((await ask()).status).toBe(401)
    const { club, cookie } = await joined(ana, 'Club A')
    expect((await ask(cookie)).status).toBe(200)
    await w.store.removeMember(club.id, (await w.store.findPerson('g-ana'))!.id)
    expect((await ask(cookie)).status).toBe(403)
  })

  it('a deploy without the master key has no such route, and the rest works', async () => {
    w = await makeWorld({ masterKey: undefined })
    const { cookie } = await joined(ana, 'Club A')
    expect((await ask(cookie)).status).toBe(404)
    expect((await w.call('GET', '/api/talent/session', { cookie })).status).toBe(200)
  })

  it('is only read: any other method is a 405', async () => {
    const { cookie } = await joined(ana, 'Club A')
    expect((await w.call('POST', '/api/talent/key', { cookie })).status).toBe(405)
  })
})
