// @vitest-environment node
import { beforeEach, describe, expect, it } from 'vitest'
import { makeWorld, type World } from '../../test/talentWorld'
import { RULES } from './rateLimit'

/** The rate limit of the routes that anybody can hit (#1363): the login, the callback and the invitations. A counter per route and client in the database (the functions of Vercel keep no memory between calls). */
interface Person { sub: string; email: string; name?: string }
const ana: Person = { sub: 'g-ana', email: 'ana@gmail.com', name: 'Ana' }
let w: World
beforeEach(async () => { w = await makeWorld() })

const hit = (n: number, run: () => Promise<Response>) => Promise.all(Array.from({ length: n }, run))
const login = (ip?: string) => w.call('GET', '/api/talent/login', { ip })

describe('the rate limit of the Talent routes (#1363)', () => {
  it('lets through up to the limit and then answers 429 with the time to wait, in the same JSON as the other errors', async () => {
    const { limit, windowSec } = RULES.login
    for (let i = 0; i < limit; i++) expect((await login('1.2.3.4')).status).toBe(302)
    const refused = await login('1.2.3.4')
    expect(refused.status).toBe(429)
    expect(Number(refused.headers.get('retry-after'))).toBeGreaterThan(0)
    expect(Number(refused.headers.get('retry-after'))).toBeLessThanOrEqual(windowSec)
    expect(await refused.json()).toEqual({ error: 'rate_limited' })
  })

  it('counts each client apart (one person hammering does not lock the club behind the same office out)', async () => {
    for (let i = 0; i <= RULES.login.limit; i++) await login('1.2.3.4')
    expect((await login('1.2.3.4')).status).toBe(429)
    expect((await login('5.6.7.8')).status).toBe(302)
  })

  it('uses the client the platform says (the first of x-forwarded-for) and not a header a caller can add after it', async () => {
    for (let i = 0; i <= RULES.login.limit; i++) await login('1.2.3.4, 9.9.9.9')
    expect((await login('1.2.3.4, 7.7.7.7')).status).toBe(429)               // same first address: the same client
  })

  it('opens again when the window is over', async () => {
    for (let i = 0; i <= RULES.login.limit; i++) await login('1.2.3.4')
    expect((await login('1.2.3.4')).status).toBe(429)
    w.clock.now += RULES.login.windowSec + 1
    expect((await login('1.2.3.4')).status).toBe(302)
  })

  it('also limits the callback (a failed one counts: it is the one an attacker repeats) and the invitations', async () => {
    const cb = RULES.callback.limit
    for (let i = 0; i < cb; i++) expect((await w.call('GET', '/api/talent/callback?code=c&state=x', { ip: '1.2.3.4' })).status).toBe(302)
    expect((await w.call('GET', '/api/talent/callback?code=c&state=x', { ip: '1.2.3.4' })).status).toBe(429)
    const club = await w.store.createClub('Club A')
    await w.store.invite(club.id, ana.email, 'admin', w.clock.now - 10)
    const { cookie } = await w.signIn(ana)
    const send = () => w.call('POST', '/api/talent/invitations', { cookie: cookie ?? '', ip: '8.8.8.8', body: { email: 'z@gmail.com', role: 'lector' } })
    for (let i = 0; i < RULES.invitations.limit; i++) expect((await send()).status).toBe(201)
    expect((await send()).status).toBe(429)
  })

  it('does not limit the session, which the page asks on every load', async () => {
    await hit(RULES.login.limit * 3, () => w.call('GET', '/api/talent/session', { ip: '1.2.3.4' }))
    expect((await w.call('GET', '/api/talent/session', { ip: '1.2.3.4' })).status).toBe(401)
  })

  it('keeps no IP address: the database has a hash of the client, and the old windows are cleaned', async () => {
    await login('203.0.113.7')
    const rows = (await w.store.rateLimitRows())
    expect(JSON.stringify(rows)).not.toContain('203.0.113.7')
    w.clock.now += 2 * 86_400
    await login('203.0.113.8')
    expect((await w.store.rateLimitRows()).length).toBe(1)                   // the window of two days ago is gone
  })

  it('refuses cleanly when many requests arrive at once (no more than the limit pass)', async () => {
    const answers = await hit(RULES.login.limit + 10, () => login('1.2.3.4'))
    expect(answers.filter(r => r.status === 302)).toHaveLength(RULES.login.limit)
    expect(answers.filter(r => r.status === 429)).toHaveLength(10)
  })
})
