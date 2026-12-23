// HMAC-SHA256 signed tokens (#985): `base64url(payload).base64url(signature)`. The payload carries its KIND (`typ`): a token of one kind never opens as another (a login cookie is not a session).
import { fromB64u, toB64u, utf8 } from './base64url.js'

const MIN_SECRET = 32

async function key(secret: string): Promise<CryptoKey> {
  if (secret.length < MIN_SECRET) throw new Error(`the secret must have at least ${MIN_SECRET} characters`)
  return crypto.subtle.importKey('raw', utf8(secret), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign', 'verify'])
}

export async function sign(payload: Record<string, unknown>, secret: string): Promise<string> {
  const body = toB64u(utf8(JSON.stringify(payload)))
  const signature = await crypto.subtle.sign('HMAC', await key(secret), utf8(body))
  return `${body}.${toB64u(new Uint8Array(signature))}`
}

/** The payload of a token of kind ``typ`` that the secret signed and that has not expired at ``nowSec``; ``null`` for anything else. The signature is checked in constant time (``subtle.verify``). */
export async function open(token: string | undefined, typ: string, secret: string, nowSec: number): Promise<Record<string, unknown> | null> {
  try {
    const parts = (token ?? '').split('.')
    if (parts.length !== 2) return null
    const valid = await crypto.subtle.verify('HMAC', await key(secret), fromB64u(parts[1]), utf8(parts[0]))
    if (!valid) return null
    const payload = JSON.parse(new TextDecoder().decode(fromB64u(parts[0])))
    if (payload === null || typeof payload !== 'object' || payload.typ !== typ || typeof payload.exp !== 'number' || payload.exp <= nowSec) return null
    return payload
  } catch {
    return null
  }
}

export interface LoginState { state: string; nonce: string; verifier: string }
export const LOGIN_TTL_SECONDS = 600

export const signLoginState = (login: LoginState, secret: string, nowSec: number): Promise<string> =>
  sign({ typ: 'login', ...login, iat: nowSec, exp: nowSec + LOGIN_TTL_SECONDS }, secret)
