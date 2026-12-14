// @vitest-environment node
import { describe, expect, it } from 'vitest'
import { SESSION_TTL_SECONDS, signSession, verifySession } from './session'
import { signLoginState } from './signed'

const SECRET = 'a-secret-of-at-least-32-characters-long!!'
const NOW = 1_800_000_000

describe('the signed session (#985)', () => {
  it('a session signed with the secret is read back with its person and expiry', async () => {
    const token = await signSession('google-sub-1', SECRET, NOW)
    expect(await verifySession(token, SECRET, NOW + 10)).toEqual({ sub: 'google-sub-1', iat: NOW, exp: NOW + SESSION_TTL_SECONDS })
  })

  it('an expired session, another secret and a tampered payload are nobody', async () => {
    const token = await signSession('google-sub-1', SECRET, NOW)
    expect(await verifySession(token, SECRET, NOW + SESSION_TTL_SECONDS)).toBeNull()                       // the second of its expiry is already out
    expect(await verifySession(token, 'another-secret-of-at-least-32-characters!!', NOW)).toBeNull()
    const [payload, signature] = token.split('.')
    const forged = `${btoa(JSON.stringify({ typ: 'session', sub: 'admin', iat: NOW, exp: NOW + 99999 })).replace(/=+$/, '')}.${signature}`
    expect(payload).not.toBe(forged.split('.')[0])
    expect(await verifySession(forged, SECRET, NOW)).toBeNull()
  })

  it('garbage is nobody, whatever it looks like', async () => {
    for (const junk of ['', 'abc', 'a.b', 'a.b.c', '.', '..']) expect(await verifySession(junk, SECRET, NOW)).toBeNull()
  })

  it('a token of the login step cannot be used as a session (each kind opens only its own)', async () => {
    const login = await signLoginState({ state: 's', nonce: 'n', verifier: 'v' }, SECRET, NOW)
    expect(await verifySession(login, SECRET, NOW)).toBeNull()
  })

  it('a short secret is refused: a weak key would sign anything', async () => {
    await expect(signSession('x', 'short', NOW)).rejects.toThrow(/secret/i)
  })
})
