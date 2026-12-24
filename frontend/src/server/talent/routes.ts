// The routes of Talent under ``/api/talent/*`` (#987), one handler for all of them (``api/talent.ts``, the function of Vercel). With no configuration (``deps`` null) every route is a 404, as if it did not exist:
// the project of Analytics shares the folder and must expose nothing. Permissions are the matrix of #895: the club always comes from the session (``resolveAccess`` asks the store on every request), never from
// the body or the url; a write from another origin is refused; a person of another club is a 404, the same answer as for nobody.
import { resolveAccess, type Access, type Need, type Role } from '../auth/access.js'
import { verifyIdToken } from '../auth/idToken.js'
import { finishLogin, startLogin } from '../auth/login.js'
import { SESSION_TTL_SECONDS, signSession } from '../auth/session.js'
import type { TalentStore } from '../store/talentStore.js'
import { clubs, invitations, members } from './clubRoutes.js'
import { exchangeCode, googleKeys } from './google.js'
import { decisions, moderate, proposals, undo } from './linkRoutes.js'
import { limited } from './rateLimit.js'
import { readerScope, scopeKey } from './readerKey.js'
import { cookieLine, json, LOGIN_COOKIE, readCookies, redirect, sameOrigin, SESSION_COOKIE } from './http.js'

/** ``masterKey`` (#1375) gives each club the key it reads Talent with; without it there is no such route. */
export interface TalentConfig { clientId: string; clientSecret: string; sessionSecret: string; adminEmails: string[]; publicOrigin?: string; masterKey?: string }
export interface TalentDeps { config: TalentConfig; store: TalentStore; now: () => number; fetch: typeof fetch }

const PREFIX = '/api/talent/'
const DENIED = '/?acceso=denegado'
/** Where somebody lands the first time, with the invitation they have just used (#1378): the page that says what Talent is. */
const GUIDE = '/guia'

async function login(deps: TalentDeps, origin: string): Promise<Response> {
  const { url, cookie } = await startLogin({ clientId: deps.config.clientId, redirectUri: `${origin}${PREFIX}callback` }, deps.config.sessionSecret, deps.now())
  return redirect(url, [cookieLine(LOGIN_COOKIE, cookie, 600, origin)])
}

async function callback(request: Request, deps: TalentDeps, origin: string): Promise<Response> {
  const { config, store } = deps
  const denied = () => redirect(DENIED, [cookieLine(LOGIN_COOKIE, '', 0, origin)])
  const query = new URL(request.url).searchParams
  const started = await finishLogin(readCookies(request)[LOGIN_COOKIE], { state: query.get('state') ?? '', code: query.get('code') ?? '' }, config.sessionSecret, deps.now())
  if (!started) return denied()
  const idToken = await exchangeCode(deps.fetch, config, `${origin}${PREFIX}callback`, started.code, started.verifier)
  if (!idToken) return denied()
  const checked = await verifyIdToken(idToken, { jwks: await googleKeys(deps.fetch), audience: config.clientId, nonce: started.nonce, nowSec: deps.now() })
  if (!checked.ok || !checked.identity.emailAuthoritative) return denied()
  const who = checked.identity
  await store.ensureProjectAdmin(who, config.adminEmails, deps.now())
  const person = await store.findPerson(who.sub)
  const known = Boolean(person?.membership || person?.projectAdmin)
  if (!known && !(await store.joinWithInvitation(who, deps.now())).ok) return denied()
  const session = await signSession(who.sub, config.sessionSecret, deps.now())
  return redirect(known ? '/' : GUIDE, [cookieLine(SESSION_COOKIE, session, SESSION_TTL_SECONDS, origin), cookieLine(LOGIN_COOKIE, '', 0, origin)])
}

type Allowed = Extract<Access, { status: 200 }>
async function authorize(request: Request, deps: TalentDeps, need: Need = {}): Promise<Allowed | Response> {
  const access = await resolveAccess(readCookies(request)[SESSION_COOKIE], deps.config.sessionSecret, deps.store, deps.now(), need)
  if (access.status === 401) return json(401, { error: 'no_session' })
  if (access.status === 403) return json(403, { error: 'forbidden' })
  return access
}
/** A route of a club: a session with the role, and a club (the administrator of the project has none: it uses the routes of the project). */
async function ofClub(request: Request, deps: TalentDeps, role: Role): Promise<(Allowed & { clubId: string }) | Response> {
  const access = await authorize(request, deps, { role })
  if (access instanceof Response) return access
  return access.clubId ? { ...access, clubId: access.clubId } : json(403, { error: 'forbidden' })
}

async function session(request: Request, deps: TalentDeps): Promise<Response> {
  const access = await authorize(request, deps)
  if (access instanceof Response) return access
  const club = access.clubId ? await deps.store.getClub(access.clubId) : null
  return json(200, { personId: access.personId, clubId: access.clubId, clubName: club?.name ?? null, role: access.role, projectAdmin: access.projectAdmin })
}

/** The key this person reads the published data with (#1375): the one of their club, or of the project. Only for this page: ``json`` answers ``no-store`` and the web keeps it in memory. */
async function key(request: Request, deps: TalentDeps, masterKey: string): Promise<Response> {
  const access = await authorize(request, deps)
  if (access instanceof Response) return access
  const scope = readerScope(access)
  return scope ? json(200, { scope, key: await scopeKey(masterKey, scope) }) : json(403, { error: 'forbidden' })
}

const guards = { authorize, ofClub }
const WRITES = new Set(['POST', 'PATCH', 'DELETE'])

/** The route that was asked. ``vercel.json`` sends it to the function as ``/api/talent?path=…`` and Vercel does not say which of the two addresses the function sees: both are the same request (#1397). */
const pathOf = ({ pathname, searchParams }: URL): string => (`${pathname}/` === PREFIX ? `${PREFIX}${searchParams.get('path') ?? ''}` : pathname)

export async function handleTalent(request: Request, deps: TalentDeps | null): Promise<Response> {
  const path = pathOf(new URL(request.url))
  if (!deps || !path.startsWith(PREFIX)) return new Response('Not found', { status: 404 })
  const origin = deps.config.publicOrigin ?? new URL(request.url).origin
  if (WRITES.has(request.method) && !sameOrigin(request, origin)) return json(403, { error: 'origin' })
  const [route, id, ...rest] = path.slice(PREFIX.length).replace(/\/$/, '').split('/')
  const method = request.method
  const only = (allowed: string, run: () => Promise<Response>) => (method === allowed ? run() : Promise.resolve(json(405, { error: 'method' })))
  if (route === 'clubs') return clubs(request, deps, guards, [id, ...rest].filter(part => part !== undefined).map(decodeURIComponent))
  if (rest.length === 0) {
    if (route === 'login' && !id) return only('GET', async () => (await limited(request, deps, 'login')) ?? login(deps, origin))
    if (route === 'callback' && !id) return only('GET', async () => (await limited(request, deps, 'callback')) ?? callback(request, deps, origin))
    if (route === 'logout' && !id) return only('POST', async () => json(200, { ok: true }, new Headers({ 'set-cookie': cookieLine(SESSION_COOKIE, '', 0, origin) })))
    if (route === 'session' && !id) return only('GET', () => session(request, deps))
    const { masterKey } = deps.config
    if (route === 'key' && !id && masterKey) return only('GET', () => key(request, deps, masterKey))
    if (route === 'invitations' && !id) return only('POST', async () => (await limited(request, deps, 'invitations')) ?? invitations(request, deps, guards))
    if (route === 'invitations' && id) return only('DELETE', () => invitations(request, deps, guards, decodeURIComponent(id)))
    if (route === 'members' && !id) return only('GET', () => members(request, deps, guards))
    if (route === 'members' && id) return method === 'PATCH' || method === 'DELETE' ? members(request, deps, guards, decodeURIComponent(id)) : json(405, { error: 'method' })
    if (route === 'link-proposals' && !id) return method === 'GET' || method === 'POST' ? proposals(request, deps, guards) : json(405, { error: 'method' })
    if (route === 'link-proposals' && id) return only('PATCH', () => moderate(request, deps, guards, decodeURIComponent(id)))
    if (route === 'link-decisions' && !id) return method === 'GET' || method === 'POST' ? decisions(request, deps, guards) : json(405, { error: 'method' })
    if (route === 'link-decisions' && id) return only('DELETE', () => undo(request, deps, guards, decodeURIComponent(id)))
    if (route === 'export' && !id) return only('GET', async () => { const a = await ofClub(request, deps, 'admin'); return a instanceof Response ? a : json(200, await deps.store.exportClub(a.clubId)) })
  }
  return new Response('Not found', { status: 404 })
}
