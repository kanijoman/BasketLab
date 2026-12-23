// The login with the authorization-code flow and PKCE (#985; RFC 7636): ``startLogin`` builds the url of Google and the signed cookie that keeps the state, the nonce and the verifier for ten minutes;
// ``finishLogin`` hands them back only when the callback brings the same state. The code exchange and the ID token check are the callers' (idToken.ts).
import { randomB64u, toB64u, utf8 } from './base64url.js'
import { open, signLoginState } from './signed.js'

export interface OidcConfig { clientId: string; redirectUri: string; authEndpoint?: string }
export const GOOGLE_AUTH_ENDPOINT = 'https://accounts.google.com/o/oauth2/v2/auth'

export async function startLogin(config: OidcConfig, secret: string, nowSec: number): Promise<{ url: string; cookie: string }> {
  const [state, nonce, verifier] = [randomB64u(), randomB64u(), randomB64u(48)]
  const challenge = toB64u(new Uint8Array(await crypto.subtle.digest('SHA-256', utf8(verifier))))
  const url = new URL(config.authEndpoint ?? GOOGLE_AUTH_ENDPOINT)
  const params = { response_type: 'code', client_id: config.clientId, redirect_uri: config.redirectUri, scope: 'openid email', state, nonce, code_challenge: challenge, code_challenge_method: 'S256' }
  for (const [name, value] of Object.entries(params)) url.searchParams.set(name, value)
  return { url: url.toString(), cookie: await signLoginState({ state, nonce, verifier }, secret, nowSec) }
}

export async function finishLogin(cookie: string | undefined, query: { state: string; code: string }, secret: string, nowSec: number): Promise<{ code: string; verifier: string; nonce: string } | null> {
  const login = await open(cookie, 'login', secret, nowSec)
  if (!login || !query.code || typeof login.state !== 'string' || login.state !== query.state) return null
  return { code: query.code, verifier: login.verifier as string, nonce: login.nonce as string }
}
