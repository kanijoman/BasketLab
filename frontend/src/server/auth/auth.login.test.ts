// @vitest-environment node
import { describe, expect, it } from 'vitest'
import { fromB64u, toB64u, utf8 } from './base64url'
import { finishLogin, startLogin } from './login'

const SECRET = 'a-secret-of-at-least-32-characters-long!!'
const NOW = 1_800_000_000
const CONFIG = { clientId: 'client-1.apps.googleusercontent.com', redirectUri: 'https://talent.example/api/talent/callback' }

describe('the login with PKCE (#985)', () => {
  it('the url asks for the code flow with S256 and the challenge of the verifier kept in the cookie', async () => {
    const { url, cookie } = await startLogin(CONFIG, SECRET, NOW)
    const params = new URL(url).searchParams
    expect(new URL(url).origin + new URL(url).pathname).toBe('https://accounts.google.com/o/oauth2/v2/auth')
    expect([params.get('response_type'), params.get('code_challenge_method'), params.get('client_id'), params.get('redirect_uri')]).toEqual(['code', 'S256', CONFIG.clientId, CONFIG.redirectUri])
    expect(params.get('scope')).toBe('openid email')
    const done = await finishLogin(cookie, { state: params.get('state') ?? '', code: 'the-code' }, SECRET, NOW + 5)
    expect(done?.code).toBe('the-code')
    const digest = await crypto.subtle.digest('SHA-256', utf8(done?.verifier ?? ''))
    expect(params.get('code_challenge')).toBe(toB64u(new Uint8Array(digest)))
    expect(fromB64u(done?.verifier ?? '').length).toBeGreaterThanOrEqual(32)                               // RFC 7636: 43-128 characters
    expect(done?.nonce).toBe(params.get('nonce'))
  })

  it('every login has its own state, nonce and verifier', async () => {
    const a = new URL((await startLogin(CONFIG, SECRET, NOW)).url).searchParams
    const b = new URL((await startLogin(CONFIG, SECRET, NOW)).url).searchParams
    expect([a.get('state') === b.get('state'), a.get('nonce') === b.get('nonce'), a.get('code_challenge') === b.get('code_challenge')]).toEqual([false, false, false])
  })

  it('a callback with another state (a forged or replayed one), after ten minutes, or with no cookie is refused', async () => {
    const { url, cookie } = await startLogin(CONFIG, SECRET, NOW)
    const state = new URL(url).searchParams.get('state') ?? ''
    expect(await finishLogin(cookie, { state: 'forged', code: 'c' }, SECRET, NOW)).toBeNull()
    expect(await finishLogin(cookie, { state, code: 'c' }, SECRET, NOW + 601)).toBeNull()
    expect(await finishLogin(undefined, { state, code: 'c' }, SECRET, NOW)).toBeNull()
    expect(await finishLogin(cookie, { state, code: '' }, SECRET, NOW)).toBeNull()
    expect(await finishLogin(cookie, { state, code: 'c' }, 'another-secret-of-at-least-32-characters!!', NOW)).toBeNull()
  })
})
