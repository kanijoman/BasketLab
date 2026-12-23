// The routes of the proposals of identity links (#980) and their moderation (#898), split from ``routes.ts``: the guards come from it (the club always from the session). An analyst proposes, the
// administrator of the project applies or dismisses, and applied ones are what ``decisions/links.json`` of the pipeline contains.
import type { Access, Need, Role } from '../auth/access.js'
import { LINK_SOURCES, type LinkDecision } from '../store/linkProposals.js'
import type { TalentDeps } from './routes.js'
import { json, readBody } from './http.js'

type Allowed = Extract<Access, { status: 200 }>
export interface Guards {
  authorize(request: Request, deps: TalentDeps, need?: Need): Promise<Allowed | Response>
  ofClub(request: Request, deps: TalentDeps, role: Role): Promise<(Allowed & { clubId: string }) | Response>
}

const MAX_REASON = 500
const MAX_ALIASES = 100                                                                                  // the pipeline makes no limit on an alias group: the cap is only a bound on the body, and a list is never truncated
const text = (value: unknown) => (typeof value === 'string' ? value.trim() : '')

/** The decision of a request body, or null when the pipeline would not accept it (the same rules as ``link_decisions.parse_link_decisions``). */
export function parseDecision(body: Record<string, unknown> | null): LinkDecision | null {
  const [source, external, feb, status, reason] = [text(body?.source), text(body?.external), text(body?.feb), text(body?.status), text(body?.reason)]
  const aliases = body?.aliases === undefined ? [] : body.aliases
  const validAliases = Array.isArray(aliases) && aliases.length <= MAX_ALIASES && aliases.every(a => typeof a === 'string' && /^feb:.+/.test(a))
  if (!(LINK_SOURCES as readonly string[]).includes(source) || !external || !/^feb:.+/.test(feb) || (status !== 'linked' && status !== 'rejected') || !reason || reason.length > MAX_REASON || !validAliases) return null
  return { source: source as LinkDecision['source'], external, feb, status, reason, ...((aliases as string[]).length ? { aliases: aliases as string[] } : {}) }
}

export async function proposals(request: Request, deps: TalentDeps, guards: Guards): Promise<Response> {
  if (request.method === 'POST') {
    const access = await guards.ofClub(request, deps, 'analista')
    if (access instanceof Response) return access
    const decision = parseDecision(await readBody(request))
    if (!decision) return json(400, { error: 'invalid' })
    const made = await deps.store.proposals.propose(access.clubId, access.personId, decision, deps.now())
    return made.ok ? json(201, { id: made.id }) : json(409, { error: 'duplicate' })
  }
  const access = await guards.authorize(request, deps, { role: 'analista' })
  if (access instanceof Response) return access
  if (access.projectAdmin) return json(200, { proposals: await deps.store.proposals.listPending() })
  return access.clubId ? json(200, { proposals: await deps.store.proposals.listForClub(access.clubId) }) : json(403, { error: 'forbidden' })
}

export async function moderate(request: Request, deps: TalentDeps, guards: Guards, id: string): Promise<Response> {
  const access = await guards.authorize(request, deps, { projectAdmin: true })
  if (access instanceof Response) return access
  const state = (await readBody(request))?.state
  if (state !== 'applied' && state !== 'dismissed') return json(400, { error: 'invalid' })
  const done = await deps.store.proposals.resolve(id, access.personId, state, deps.now())
  if (done.ok) return json(200, { ok: true })
  return done.reason === 'conflict' ? json(409, { error: 'conflict' }) : json(404, { error: 'not_found' })
}

/** ``decisions/links.json`` as the pipeline reads it: format 1 and the applied decisions, sorted, no timestamp. */
export async function decisions(request: Request, deps: TalentDeps, guards: Guards): Promise<Response> {
  const access = await guards.authorize(request, deps, { projectAdmin: true })
  return access instanceof Response ? access : json(200, { format: 1, decisions: await deps.store.proposals.appliedDecisions() })
}
