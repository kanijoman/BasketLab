// Proposals of identity links and their moderation (#980, #898), over the same ``Sql`` as the store of the staff. An analyst of a club PROPOSES a decision (this external player IS / is NOT that FEB person); the
// administrator of the project APPLIES or DISMISSES it, DECIDES a pair with no proposal and can UNDO what is applied (#1400). What is applied is exactly the content of ``decisions/links.json`` that the pipeline reads
// (``src/market/link_decisions.py``): the author is the CLUB or the project, never a person (the file lives in an archive; no personal data), and applying what the pipeline would refuse (two links for one external,
// one pair linked and rejected) is refused here, so the run never stops on it. With the source ``feb`` (#1413) the external is another id of FEB: the two are one person, or they are not, and a person may have several.
import type { Sql } from './sql.js'

export const LINK_SOURCES = ['fiba', 'acb', 'fbcyl', 'ncaa', 'feb'] as const
export type LinkSource = (typeof LINK_SOURCES)[number]
export type LinkStatus = 'linked' | 'rejected'
export interface LinkDecision { source: LinkSource; external: string; feb: string; status: LinkStatus; reason: string; aliases?: string[] }
/** ``clubId`` and ``clubName`` are null in what the administrator of the project decided with no proposal (#1400). */
export interface LinkProposal extends LinkDecision { id: string; clubId: string | null; clubName: string | null; state: 'pending' | 'applied' | 'dismissed'; proposedBy: string | null; createdSec: number; aliases: string[] }
export interface AppliedDecision extends LinkDecision { by: string }

/** Who signs, in ``links.json``, the decisions that no club proposed. */
const PROJECT = 'Administrador del proyecto'
type Conflict = { ok: false; reason: 'conflict' }
const CONFLICT: Conflict = { ok: false, reason: 'conflict' }

interface Row { id: string; club_id: string | null; club_name: string | null; source: LinkSource; external: string; feb: string; status: LinkStatus; reason: string; state: LinkProposal['state']; email: string | null; created_sec: string; aliases: string[] | null }
const SELECT = `SELECT l.id, l.club_id, c.name AS club_name, l.source, l.external, l.feb, l.status, l.reason, l.state, p.email, l.created_sec, l.aliases
  FROM link_proposals l LEFT JOIN clubs c ON c.id = l.club_id LEFT JOIN persons p ON p.id = l.proposed_by`
const toProposal = (r: Row): LinkProposal => ({ id: r.id, clubId: r.club_id, clubName: r.club_name, source: r.source, external: r.external, feb: r.feb, status: r.status, reason: r.reason, state: r.state, proposedBy: r.email, createdSec: Number(r.created_sec), aliases: r.aliases ?? [] })

/** The other FEB ids of the person in ``lists``, as the column keeps them: sorted, once each, null when there are none. */
const aliasColumn = (...lists: Array<string[] | null | undefined>): string | null => {
  const ids = [...new Set(lists.flatMap(l => l ?? []))].sort()
  return ids.length ? JSON.stringify(ids) : null
}

/** Whether the pipeline would refuse ``d`` next to what is applied: the external already has a staff link (another id of FEB may have several), or the pair already has a decision (the same or the opposite), written
 *  either way: two ids of FEB have no order. */
const clashes = async (tx: Sql, d: Pick<LinkDecision, 'source' | 'external' | 'feb' | 'status'>): Promise<boolean> => (await tx.query(
  `SELECT 1 FROM link_proposals WHERE state = 'applied' AND source = $1 AND ((external = $2 AND status = 'linked' AND $4 = 'linked' AND source <> 'feb') OR (external, feb) IN (($2, $3), ($3, $2))) LIMIT 1`,
  [d.source, d.external, d.feb, d.status])).rows.length > 0

export class ProposalStore {
  constructor(private readonly sql: Sql) {}

  async propose(clubId: string, personId: string, d: LinkDecision, nowSec: number): Promise<{ ok: true; id: string } | { ok: false; reason: 'duplicate' }> {
    const id = crypto.randomUUID()
    const inserted = await this.sql.query(
      `INSERT INTO link_proposals (id, club_id, source, external, feb, status, reason, proposed_by, created_sec, aliases) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10::jsonb)
       ON CONFLICT DO NOTHING RETURNING id`, [id, clubId, d.source, d.external, d.feb, d.status, d.reason, personId, nowSec, aliasColumn(d.aliases)])
    return inserted.rows.length ? { ok: true, id } : { ok: false, reason: 'duplicate' }
  }

  async listForClub(clubId: string): Promise<LinkProposal[]> {
    return (await this.sql.query<Row>(`${SELECT} WHERE l.club_id = $1 ORDER BY l.created_sec, l.id`, [clubId])).rows.map(toProposal)
  }

  /** What the administrator of the project works on: the pending proposals of every club and every decision applied (to undo it). */
  async listForProject(): Promise<LinkProposal[]> {
    return (await this.sql.query<Row>(`${SELECT} WHERE l.state <> 'dismissed' ORDER BY l.created_sec, l.id`)).rows.map(toProposal)
  }

  /** Apply or dismiss a pending proposal. Applying what the pipeline would refuse is a ``conflict`` (``clashes``). */
  resolve(id: string, personId: string, state: 'applied' | 'dismissed', nowSec: number): Promise<{ ok: true } | Conflict | { ok: false; reason: 'not_pending' }> {
    return this.settling(async tx => {
      const row = (await tx.query<Pick<Row, 'source' | 'external' | 'feb' | 'status'>>(`SELECT source, external, feb, status FROM link_proposals WHERE id = $1 AND state = 'pending' FOR UPDATE`, [id])).rows[0]
      if (!row) return { ok: false, reason: 'not_pending' }
      if (state === 'applied' && await clashes(tx, row)) return CONFLICT
      await tx.query(`UPDATE link_proposals SET state = $2, resolved_by = $3, resolved_sec = $4 WHERE id = $1`, [id, state, personId, nowSec])
      return { ok: true }
    })
  }

  /** The administrator of the project decides a pair (#1400): the decision is applied at once, signed by the project. When a club had already proposed the same, its proposal (the oldest one) is what is applied: the
   *  club stays the author and sees it applied. The other FEB ids of the person that either of them knew are kept (the pipeline puts the decision on the person, #1407). It answers the decision as the
   *  list has it from now on: whoever decided may not know yet that a club had proposed it. */
  decide(personId: string, d: LinkDecision, nowSec: number): Promise<{ ok: true; decision: LinkProposal } | Conflict> {
    return this.settling(async tx => {
      const applied = async (id: string) => ({ ok: true as const, decision: toProposal((await tx.query<Row>(`${SELECT} WHERE l.id = $1`, [id])).rows[0]) })
      if (await clashes(tx, d)) return CONFLICT
      const proposed = (await tx.query<Pick<Row, 'id' | 'aliases'>>(
        `SELECT id, aliases FROM link_proposals WHERE state = 'pending' AND source = $1 AND external = $2 AND feb = $3 AND status = $4 ORDER BY created_sec, id LIMIT 1 FOR UPDATE`, [d.source, d.external, d.feb, d.status])).rows[0]
      if (proposed) {
        await tx.query(`UPDATE link_proposals SET state = 'applied', aliases = $2::jsonb, resolved_by = $3, resolved_sec = $4 WHERE id = $1`, [proposed.id, aliasColumn(proposed.aliases, d.aliases), personId, nowSec])
        return applied(proposed.id)
      }
      const id = crypto.randomUUID()
      await tx.query(
        `INSERT INTO link_proposals (id, source, external, feb, status, reason, proposed_by, created_sec, state, resolved_by, resolved_sec, aliases) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, 'applied', $7, $8, $9::jsonb)`,
        [id, d.source, d.external, d.feb, d.status, d.reason, personId, nowSec, aliasColumn(d.aliases)])
      return applied(id)
    })
  }

  /** Take back a decision that is applied, whoever proposed it (#1400): the pair is undecided again. Whether there was one: a pending proposal is not touched (that is ``resolve``). */
  async undo(id: string, personId: string, nowSec: number): Promise<boolean> {
    return (await this.sql.query(`UPDATE link_proposals SET state = 'dismissed', resolved_by = $2, resolved_sec = $3 WHERE id = $1 AND state = 'applied' RETURNING id`, [id, personId, nowSec])).rows.length > 0
  }

  /** A transaction that may apply a decision: when another one committed the clash first, the unique indexes of the schema catch it and it is a ``conflict`` too. */
  private async settling<T>(run: (tx: Sql) => Promise<T | Conflict>): Promise<T | Conflict> {
    try {
      return await this.sql.transaction(run)
    } catch (error) {
      if ((error as { code?: string }).code === '23505') return CONFLICT
      throw error
    }
  }

  /** The applied decisions as ``decisions/links.json`` wants them: sorted by source, external, FEB id and status, the club (or the project) as author, no timestamps. */
  async appliedDecisions(): Promise<AppliedDecision[]> {
    const { rows } = await this.sql.query<{ source: LinkSource; external: string; feb: string; status: LinkStatus; reason: string; club_name: string | null; aliases: string[] | null }>(
      `SELECT l.source, l.external, l.feb, l.status, l.reason, c.name AS club_name, l.aliases FROM link_proposals l LEFT JOIN clubs c ON c.id = l.club_id
       WHERE l.state = 'applied' ORDER BY l.source, l.external, l.feb, l.status`)
    return rows.map(r => ({ source: r.source, external: r.external, feb: r.feb, status: r.status, reason: r.reason, by: r.club_name ?? PROJECT, ...(r.aliases?.length ? { aliases: r.aliases } : {}) }))
  }
}
