// The session of the staff (#985): a signed cookie value with the person (`sub` of the provider) and a short expiry. It says WHO; the club and the role are asked of the store on every request (access.ts).
import { open, sign } from './signed.js'

export const SESSION_TTL_SECONDS = 8 * 3600
export interface SessionClaims { sub: string; iat: number; exp: number }

export const signSession = (sub: string, secret: string, nowSec: number, ttl: number = SESSION_TTL_SECONDS): Promise<string> =>
  sign({ typ: 'session', sub, iat: nowSec, exp: nowSec + ttl }, secret)

export async function verifySession(token: string | undefined, secret: string, nowSec: number): Promise<SessionClaims | null> {
  const payload = await open(token, 'session', secret, nowSec)
  if (!payload || typeof payload.sub !== 'string' || !payload.sub || typeof payload.iat !== 'number') return null
  return { sub: payload.sub, iat: payload.iat, exp: payload.exp as number }
}
