// A whole Talent server in memory for the tests of the routes (#987): PGlite for the store and a FAKE GOOGLE that behaves like the real one where it matters — it checks the PKCE verifier against
// the challenge of the login url, the code, the redirect and the client, and signs ID tokens (RS256) with the nonce it was given.
import { TalentStore } from '../server/store/talentStore'
import { handleTalent, type TalentDeps } from '../server/talent/routes'
import { toB64u, utf8 } from '../server/auth/base64url'
import { makeIssuer, type TestIssuer } from './authKeys'
import { memorySql } from './pgliteSql'

export const ORIGIN = 'https://talent.example'
export const CLIENT_ID = 'client-1.apps.googleusercontent.com'
const NOW = 1_800_000_000

export interface Who { sub: string; email: string; name?: string; hd?: string }
export interface World {
  store: TalentStore
  clock: { now: number }
  adminEmails: string[]
  call: (method: string, path: string, init?: { cookie?: string; body?: unknown; origin?: string | null; ip?: string }) => Promise<Response>
  signIn: (who: Who, over?: { tokenFails?: boolean; wrongNonce?: boolean }) => Promise<{ response: Response; cookie: string | null }>
}

/** The value of a cookie the response sets (``name=value``), or null when it does not set it / clears it. */
export function setCookie(response: Response, name: string): string | null {
  const line = response.headers.getSetCookie().find(c => c.startsWith(`${name}=`))
  if (!line || /Max-Age=0/i.test(line) || line.startsWith(`${name}=;`)) return null
  return line.split(';')[0]
}

/** The master key of Talent in this world: long enough and no secret at all. */
export const MASTER_KEY = 'a-master-secret-of-talent-for-the-tests'

/** ``rewritten``: the function sees the address ``vercel.json`` sends the request to (``/api/talent?path=session``) instead of the one the browser asked (#1397: Vercel does not say which one it gives). */
export async function makeWorld(opts: { configured?: boolean; masterKey?: string; rewritten?: boolean } = {}): Promise<World> {
  const store = new TalentStore(await memorySql())
  await store.migrate()
  const issuer: TestIssuer = await makeIssuer()
  const clock = { now: NOW }
  const adminEmails: string[] = ['owner@basketlab.es']
  const pending = new Map<string, { challenge: string; nonce: string; who: Who; redirect: string }>()
  let current: { who: Who; over: { tokenFails?: boolean; wrongNonce?: boolean } } | null = null

  const fetchFake: typeof fetch = async (input, init) => {
    const url = String(input)
    if (url === 'https://www.googleapis.com/oauth2/v3/certs') return Response.json({ keys: issuer.jwks })
    if (url === 'https://oauth2.googleapis.com/token') {
      const form = new URLSearchParams(String(init?.body))
      const grant = pending.get(form.get('code') ?? '')
      const digest = toB64u(new Uint8Array(await crypto.subtle.digest('SHA-256', utf8(form.get('code_verifier') ?? ''))))
      if (!grant || current?.over.tokenFails || form.get('client_id') !== CLIENT_ID || form.get('client_secret') !== 'the-client-secret' || form.get('redirect_uri') !== grant.redirect || digest !== grant.challenge) return Response.json({ error: 'invalid_grant' }, { status: 400 })
      const { who } = grant
      const idToken = await issuer.sign({ iss: 'https://accounts.google.com', aud: CLIENT_ID, sub: who.sub, email: who.email, email_verified: true, nonce: current?.over.wrongNonce ? 'other' : grant.nonce, iat: clock.now - 5, exp: clock.now + 3000, name: who.name, ...(who.hd ? { hd: who.hd } : {}) })
      return Response.json({ id_token: idToken, access_token: 'unused' })
    }
    return new Response('not found', { status: 404 })
  }

  const deps: TalentDeps = { config: { clientId: CLIENT_ID, clientSecret: 'the-client-secret', sessionSecret: 'a-secret-of-at-least-32-characters-long!!', adminEmails, publicOrigin: ORIGIN, masterKey: 'masterKey' in opts ? opts.masterKey : MASTER_KEY }, store, now: () => clock.now, fetch: fetchFake }
  const call: World['call'] = (method, path, init = {}) => {
    const headers: Record<string, string> = {}
    if (init.cookie) headers.cookie = init.cookie
    if (init.ip) headers['x-forwarded-for'] = init.ip
    if (init.origin !== null) headers.origin = init.origin ?? ORIGIN
    if (init.body !== undefined) headers['content-type'] = 'application/json'
    const seen = opts.rewritten ? path.replace(/^\/api\/talent\/([^?]*)\??/, '/api/talent?path=$1&') : path
    return handleTalent(new Request(`${ORIGIN}${seen}`, { method, headers, body: init.body === undefined ? undefined : JSON.stringify(init.body) }), opts.configured === false ? null : deps)
  }

  const signIn: World['signIn'] = async (who, over = {}) => {
    current = { who, over }
    const login = await call('GET', '/api/talent/login')
    const loginCookie = setCookie(login, 'bl_login') ?? ''
    const params = new URL(login.headers.get('location') ?? ORIGIN).searchParams
    const code = `code-${who.sub}`
    pending.set(code, { challenge: params.get('code_challenge') ?? '', nonce: params.get('nonce') ?? '', who, redirect: params.get('redirect_uri') ?? '' })
    const response = await call('GET', `/api/talent/callback?code=${code}&state=${params.get('state')}`, { cookie: loginCookie })
    return { response, cookie: setCookie(response, 'bl_session') }
  }
  return { store, clock, adminEmails, call, signIn }
}
