// The check of an ID token of Google (#985): RS256 with the key of its ``kid`` in the provider's JWKS, issuer, audience, expiry, nonce and a verified email. The person is the ``sub``; the email is an attribute.
import { fromB64u, utf8, type Bytes } from './base64url.js'

export interface Jwk { kty: string; n: string; e: string; kid?: string; alg?: string }
export interface IdTokenCheck { jwks: Jwk[]; audience: string; nonce: string; nowSec: number }
/** ``emailAuthoritative``: Google owns the domain of the email (gmail.com, or the Workspace domain of the ``hd`` claim), so the email still belongs to this person; for any other ``email_verified`` only says it was verified once. */
export interface Identity { sub: string; email: string; name?: string; issuer: string; emailAuthoritative: boolean }
export type IdentityResult = { ok: true; identity: Identity } | { ok: false; reason: 'format' | 'alg' | 'key' | 'signature' | 'issuer' | 'audience' | 'expired' | 'nonce' | 'email' }

export const GOOGLE_ISSUERS = ['https://accounts.google.com', 'accounts.google.com']
const MAX_FUTURE_SKEW_SECONDS = 300
const fail = (reason: Extract<IdentityResult, { ok: false }>['reason']): IdentityResult => ({ ok: false, reason })
const text = (value: unknown): string => (typeof value === 'string' ? value.trim() : '')
const domainOf = (email: string): string => email.slice(email.lastIndexOf('@') + 1).toLowerCase()
const authoritative = (email: string, hd: unknown): boolean => domainOf(email) === 'gmail.com' || (text(hd) !== '' && text(hd).toLowerCase() === domainOf(email))

function parts(token: string): { header: Record<string, unknown>; claims: Record<string, unknown>; signed: string; signature: Bytes } | null {
  try {
    const [head, body, signature, ...rest] = token.split('.')
    if (!head || !body || !signature || rest.length) return null
    const json = (b64: string) => JSON.parse(new TextDecoder().decode(fromB64u(b64)))
    const [header, claims] = [json(head), json(body)]
    if (typeof header !== 'object' || header === null || typeof claims !== 'object' || claims === null) return null
    return { header, claims, signed: `${head}.${body}`, signature: fromB64u(signature) }
  } catch {
    return null
  }
}

export async function verifyIdToken(token: string, check: IdTokenCheck): Promise<IdentityResult> {
  const read = parts(token)
  if (!read) return fail('format')
  if (read.header.alg !== 'RS256') return fail('alg')                                                       // never "none", never a symmetric alg with the public key as secret
  const jwk = check.jwks.find(k => k.kid === read.header.kid && k.kty === 'RSA')
  if (!jwk) return fail('key')
  try {
    const key = await crypto.subtle.importKey('jwk', { kty: 'RSA', n: jwk.n, e: jwk.e, alg: 'RS256', ext: true }, { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' }, false, ['verify'])
    if (!(await crypto.subtle.verify('RSASSA-PKCS1-v1_5', key, read.signature, utf8(read.signed)))) return fail('signature')
  } catch {
    return fail('signature')
  }
  const c = read.claims
  const audiences = Array.isArray(c.aud) ? c.aud : [c.aud]
  if (!GOOGLE_ISSUERS.includes(text(c.iss))) return fail('issuer')
  if (audiences.length !== 1 || audiences[0] !== check.audience) return fail('audience')
  if (typeof c.exp !== 'number' || c.exp <= check.nowSec || (typeof c.iat === 'number' && c.iat > check.nowSec + MAX_FUTURE_SKEW_SECONDS)) return fail('expired')
  if (!check.nonce || c.nonce !== check.nonce) return fail('nonce')
  if (c.email_verified !== true || !text(c.email)) return fail('email')
  if (!text(c.sub)) return fail('format')
  return { ok: true, identity: { sub: text(c.sub), email: text(c.email), ...(text(c.name) ? { name: text(c.name) } : {}), issuer: text(c.iss), emailAuthoritative: authoritative(text(c.email), c.hd) } }
}
