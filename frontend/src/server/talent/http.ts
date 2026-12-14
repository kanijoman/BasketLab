// The HTTP details of the Talent routes (#987): cookies and the same-origin check. Web-standard ``Request``/``Response`` (what a Vercel function receives), no framework.
export const SESSION_COOKIE = 'bl_session'
export const LOGIN_COOKIE = 'bl_login'
export const COOKIE_PATH = '/api/talent'

export const json = (status: number, body: unknown, headers?: Headers): Response => {
  const out = new Headers(headers)
  out.set('content-type', 'application/json; charset=utf-8')
  out.set('cache-control', 'no-store')
  return new Response(JSON.stringify(body), { status, headers: out })
}

export function readCookies(request: Request): Record<string, string> {
  const out: Record<string, string> = {}
  for (const part of (request.headers.get('cookie') ?? '').split(';')) {
    const at = part.indexOf('=')
    if (at > 0) out[part.slice(0, at).trim()] = part.slice(at + 1).trim()
  }
  return out
}

/** A ``Set-Cookie`` line: HttpOnly (scripts cannot read it), SameSite=Lax (not sent on cross-site POSTs), Secure except on plain http (local development). ``maxAge`` 0 clears it. */
export function cookieLine(name: string, value: string, maxAge: number, origin: string): string {
  return `${name}=${value}; Path=${COOKIE_PATH}; Max-Age=${maxAge}; HttpOnly; SameSite=Lax${origin.startsWith('https://') ? '; Secure' : ''}`
}

/** A browser that writes sends ``Origin``: it must be ours. With no ``Origin`` it is not a browser (curl, a server) and carries no ambient cookie of someone else's session. */
export function sameOrigin(request: Request, origin: string): boolean {
  const sent = request.headers.get('origin')
  return sent === null || sent === origin
}

export async function readBody(request: Request): Promise<Record<string, unknown> | null> {
  try {
    const body = await request.json()
    return body !== null && typeof body === 'object' && !Array.isArray(body) ? (body as Record<string, unknown>) : null
  } catch {
    return null
  }
}

export const redirect = (location: string, cookies: string[] = []): Response => {
  const headers = new Headers({ location, 'cache-control': 'no-store' })
  for (const line of cookies) headers.append('set-cookie', line)
  return new Response(null, { status: 302, headers })
}
