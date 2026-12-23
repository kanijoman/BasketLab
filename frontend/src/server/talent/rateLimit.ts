// The rate limit of the routes anybody can reach (#1363): the login and the callback (a flood of logins or of forged callbacks) and the invitations (a flood of invitations to emails). A fixed-window counter per
// route and client in the database (``TalentStore.hit``): the functions of Vercel keep no memory between calls. The client is the first address of ``x-forwarded-for`` (the one the platform puts); the database
// keeps only a hash of it, never the address. A refused request is a 429 with ``Retry-After``. The rest of the routes (the session, which the page asks on every load) are not limited.
import { json } from './http.js'
import type { TalentDeps } from './routes.js'

/** ``limit`` requests per ``windowSec`` seconds and client. An office behind one address has room: 20 logins a minute, 30 invitations an hour. */
export const RULES = {
  login: { limit: 20, windowSec: 60 },
  callback: { limit: 20, windowSec: 60 },
  invitations: { limit: 30, windowSec: 3600 },
} as const
export type Limited = keyof typeof RULES

function clientOf(request: Request): string {
  const forwarded = request.headers.get('x-forwarded-for')?.split(',')[0]?.trim()
  return forwarded || request.headers.get('x-real-ip')?.trim() || 'unknown'
}

async function digest(text: string): Promise<string> {
  const bytes = new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text)))
  return Array.from(bytes.slice(0, 8), b => b.toString(16).padStart(2, '0')).join('')
}

/** A 429 when this client went over the limit of the route, or ``null`` to go on. */
export async function limited(request: Request, deps: TalentDeps, route: Limited): Promise<Response | null> {
  const { limit, windowSec } = RULES[route]
  const now = deps.now()
  const windowStart = now - (now % windowSec)
  const hits = await deps.store.hit(`${route}:${await digest(clientOf(request))}`, windowStart, now)
  if (hits <= limit) return null
  return json(429, { error: 'rate_limited' }, new Headers({ 'retry-after': String(Math.max(1, windowStart + windowSec - now)) }))
}
