// Proposals of identity links and their moderation (#980, #898), over the same ``Sql`` as the store of the staff. An analyst of a club PROPOSES a decision (this external player IS / is NOT that FEB person); the
// administrator of the project APPLIES or DISMISSES it. What is applied is exactly the content of ``decisions/links.json`` that the pipeline reads (``src/market/link_decisions.py``): the author is the CLUB, never a
// person (the file lives in an archive; no personal data), and applying what the pipeline would refuse (two links for one external, one pair linked and rejected) is refused here, so the run never stops on it.
import type { Sql } from './sql.js'

export const LINK_SOURCES = ['fiba', 'acb', 'fbcyl', 'ncaa'] as const
export type LinkSource = (typeof LINK_SOURCES)[number]
export type LinkStatus = 'linked' | 'rejected'
export interface LinkDecision { source: LinkSource; external: string; feb: string; status: LinkStatus; reason: string; aliases?: string[] }
export interface LinkProposal extends LinkDecision { id: string; clubId: string; clubName: string; state: 'pending' | 'applied' | 'dismissed'; proposedBy: string | null; createdSec: number; aliases: string[] }
export interface AppliedDecision extends LinkDecision { by: string }

interface Row { id: string; club_id: string; club_name: string; source: LinkSource; external: string; feb: string; status: LinkStatus; reason: string; state: LinkProposal['state']; email: string | null; created_sec: string; aliases: string[] | null }
const SELECT = `SELECT l.id, l.club_id, c.name AS club_name, l.source, l.external, l.feb, l.status, l.reason, l.state, p.email, l.created_sec, l.aliases
  FROM link_proposals l JOIN clubs c ON c.id = l.club_id LEFT JOIN persons p ON p.id = l.proposed_by`
const toProposal = (r: Row): LinkProposal => ({ id: r.id, clubId: r.club_id, clubName: r.club_name, source: r.source, external: r.external, feb: r.feb, status: r.status, reason: r.reason, state: r.state, proposedBy: r.email, createdSec: Number(r.created_sec), aliases: r.aliases ?? [] })

export class ProposalStore {
  constructor(private readonly sql: Sql) {}

  async propose(clubId: string, personId: string, d: LinkDecision, nowSec: number): Promise<{ ok: true; id: string } | { ok: false; reason: 'duplicate' }> {
    const id = crypto.randomUUID()
    const aliases = [...new Set(d.aliases ?? [])].sort()
    const inserted = await this.sql.query(
      `INSERT INTO link_proposals (id, club_id, source, external, feb, status, reason, proposed_by, created_sec, aliases) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10::jsonb)
       ON CONFLICT DO NOTHING RETURNING id`, [id, clubId, d.source, d.external, d.feb, d.status, d.reason, personId, nowSec, aliases.length ? JSON.stringify(aliases) : null])
    return inserted.rows.length ? { ok: true, id } : { ok: false, reason: 'duplicate' }
  }

  async listForClub(clubId: string): Promise<LinkProposal[]> {
    return (await this.sql.query<Row>(`${SELECT} WHERE l.club_id = $1 ORDER BY l.created_sec, l.id`, [clubId])).rows.map(toProposal)
  }

  /** Every pending proposal of every club (the moderation of the administrator of the project). */
  async listPending(): Promise<LinkProposal[]> {
    return (await this.sql.query<Row>(`${SELECT} WHERE l.state = 'pending' ORDER BY l.created_sec, l.id`)).rows.map(toProposal)
  }

  /** Apply or dismiss a pending proposal. Applying is refused (``conflict``) when the pipeline would refuse the file: the external already has a staff link, or the pair already has a decision applied (the same or the opposite). Known limit: the aliases a decision acknowledges (``aliases`` of links.json) are not captured yet. */
  async resolve(id: string, personId: string, state: 'applied' | 'dismissed', nowSec: number): Promise<{ ok: true } | { ok: false; reason: 'not_pending' | 'conflict' }> {
    try {
      return await this.resolveIn(id, personId, state, nowSec)
    } catch (error) {
      if ((error as { code?: string }).code === '23505') return { ok: false, reason: 'conflict' }       // another moderation committed the clash first: the unique indexes of the schema caught it
      throw error
    }
  }

  private resolveIn(id: string, personId: string, state: 'applied' | 'dismissed', nowSec: number): Promise<{ ok: true } | { ok: false; reason: 'not_pending' | 'conflict' }> {
    return this.sql.transaction(async tx => {
      const row = (await tx.query<{ source: string; external: string; feb: string; status: LinkStatus }>(`SELECT source, external, feb, status FROM link_proposals WHERE id = $1 AND state = 'pending' FOR UPDATE`, [id])).rows[0]
      if (!row) return { ok: false, reason: 'not_pending' } as const
      if (state === 'applied') {
        const clash = await tx.query(
          `SELECT 1 FROM link_proposals WHERE state = 'applied' AND source = $1 AND external = $2 AND ((status = 'linked' AND $4 = 'linked') OR feb = $3) LIMIT 1`, [row.source, row.external, row.feb, row.status])
        if (clash.rows.length) return { ok: false, reason: 'conflict' } as const
      }
      await tx.query(`UPDATE link_proposals SET state = $2, resolved_by = $3, resolved_sec = $4 WHERE id = $1`, [id, state, personId, nowSec])
      return { ok: true } as const
    })
  }

  /** The applied decisions as ``decisions/links.json`` wants them: sorted by source, external, FEB id and status, the club as author, no timestamps. */
  async appliedDecisions(): Promise<AppliedDecision[]> {
    const { rows } = await this.sql.query<{ source: LinkSource; external: string; feb: string; status: LinkStatus; reason: string; club_name: string; aliases: string[] | null }>(
      `SELECT l.source, l.external, l.feb, l.status, l.reason, c.name AS club_name, l.aliases FROM link_proposals l JOIN clubs c ON c.id = l.club_id
       WHERE l.state = 'applied' ORDER BY l.source, l.external, l.feb, l.status`)
    return rows.map(r => ({ source: r.source, external: r.external, feb: r.feb, status: r.status, reason: r.reason, by: r.club_name, ...(r.aliases?.length ? { aliases: r.aliases } : {}) }))
  }
}
