// @vitest-environment node
import { beforeAll, describe, expect, it } from 'vitest'
import { makeIssuer, tamper, type TestIssuer } from '../../test/authKeys'
import { verifyIdToken } from './idToken'

const NOW = 1_800_000_000
const AUDIENCE = 'client-1.apps.googleusercontent.com'
const GOOD = { iss: 'https://accounts.google.com', aud: AUDIENCE, sub: '1100', email: 'Ana@Club.es', email_verified: true, nonce: 'n-1', iat: NOW - 10, exp: NOW + 3000, name: 'Ana' }

let issuer: TestIssuer
beforeAll(async () => { issuer = await makeIssuer() })
const check = (token: string, over: Partial<{ nonce: string; nowSec: number; audience: string }> = {}) =>
  verifyIdToken(token, { jwks: issuer.jwks, audience: AUDIENCE, nonce: 'n-1', nowSec: NOW, ...over })

describe('the ID token of Google (#985)', () => {
  it('a good token gives the person: the sub is the key and the email an attribute', async () => {
    expect(await check(await issuer.sign(GOOD))).toEqual({ ok: true, identity: { sub: '1100', email: 'Ana@Club.es', name: 'Ana', issuer: 'https://accounts.google.com', emailAuthoritative: false } })
    expect((await check(await issuer.sign({ ...GOOD, iss: 'accounts.google.com' }))).ok).toBe(true)         // Google uses both spellings
  })

  it.each([
    ['another issuer', { iss: 'https://evil.example' }, 'issuer'],
    ['another audience', { aud: 'someone-else' }, 'audience'],
    ['an expired token', { exp: NOW }, 'expired'],
    ['another nonce (a replayed login)', { nonce: 'other' }, 'nonce'],
    ['an email that is not verified', { email_verified: false }, 'email'],
    ['an email as a string "true"', { email_verified: 'true' }, 'email'],
    ['no email', { email: undefined }, 'email'],
    ['no sub', { sub: '' }, 'format'],
    ['a token issued in the future', { iat: NOW + 3600 }, 'expired'],
  ])('refuses %s', async (_name, over, reason) => {
    expect(await check(await issuer.sign({ ...GOOD, ...over }))).toEqual({ ok: false, reason })
  })

  it('refuses what the signature does not prove: a tampered payload, another key, alg none or HS256, an unknown kid', async () => {
    const good = await issuer.sign(GOOD)
    expect(await check(tamper(good))).toEqual({ ok: false, reason: 'signature' })
    const other = await makeIssuer()                                                                          // same kid, another key
    expect(await check(await other.sign(GOOD))).toEqual({ ok: false, reason: 'signature' })
    expect(await check(await issuer.sign(GOOD, { alg: 'none' }))).toEqual({ ok: false, reason: 'alg' })
    expect(await check(await issuer.sign(GOOD, { alg: 'HS256' }))).toEqual({ ok: false, reason: 'alg' })
    expect(await check(await issuer.sign(GOOD, { kid: 'unknown' }))).toEqual({ ok: false, reason: 'key' })
  })

  it('Google is authoritative for the email of gmail.com and of a Workspace domain (the hd claim of that same domain); for any other it only says it was verified once (review of #1361)', async () => {
    const authoritative = async (over: Record<string, unknown>) => { const r = await check(await issuer.sign({ ...GOOD, ...over })); return r.ok && r.identity.emailAuthoritative }
    expect(await authoritative({ email: 'ana@gmail.com' })).toBe(true)
    expect(await authoritative({ email: 'Ana@GMAIL.com' })).toBe(true)
    expect(await authoritative({ email: 'ana@club.es', hd: 'club.es' })).toBe(true)
    expect(await authoritative({ email: 'ana@club.es', hd: 'otro.es' })).toBe(false)                          // an hd that is not the domain of the email proves nothing
    expect(await authoritative({ email: 'ana@club.es' })).toBe(false)
    expect(await authoritative({ email: 'ana@evilgmail.com' })).toBe(false)
  })

  it('garbage is a format error, never an exception', async () => {
    for (const junk of ['', 'a.b', 'a.b.c', '...', 'x'.repeat(50)]) expect((await check(junk)).ok).toBe(false)
  })

  it('an audience given as a list counts only when it is exactly ours', async () => {
    expect((await check(await issuer.sign({ ...GOOD, aud: [AUDIENCE] }))).ok).toBe(true)
    expect((await check(await issuer.sign({ ...GOOD, aud: [AUDIENCE, 'another'] }))).ok).toBe(false)
  })
})
