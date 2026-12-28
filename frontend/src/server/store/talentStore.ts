// The store of the staff (#986): clubs, people, memberships and invitations over a ``Sql`` (Neon in production, PGlite in the tests). It implements the ``AccessStore`` of the auth core: the membership is
// read from the database on every request (#985, invariant 4). Every operation of a club takes its ``clubId`` and filters by it (invariant 3); it comes from the session, never from the request.
import type { AccessStore, Role, StoredPerson } from '../auth/access.js'
import { acceptInvitation, INVITATION_TTL_SECONDS } from '../auth/invitation.js'
import type { Identity } from '../auth/idToken.js'
import { ProposalStore } from './linkProposals.js'
import { SCHEMA } from './schema.js'
import type { Sql } from './sql.js'

export interface Club { id: string; name: string }
export interface Member { personId: string; email: string; name: string | null; role: Role }
/** An invitation nobody has used. ``expired`` by the clock of the server: the one of the reader may be wrong. */
export interface PendingInvitation { id: string; email: string; role: Role; expiresSec: number; expired: boolean }
/** A club as the administrator of the project sees it (#1395): how many people, never who; of the invitations, the ones to administrators, which are the ones they make. ``access`` as ``clubsWithAccess``. */
export interface ClubOverview extends Club { members: number; admins: number; access: boolean; invitations: PendingInvitation[] }
export type Invited = { ok: true; invitation: PendingInvitation } | { ok: false; reason: 'member' }
export type Joined = { ok: true; clubId: string; role: Role } | { ok: false; reason: 'none' | 'expired' | 'member' | 'unverified' }
type Who = Pick<Identity, 'sub' | 'email' | 'emailAuthoritative'> & { name?: string }
class Rollback extends Error {}                                                                          // thrown inside a transaction to undo it and answer with ``outcome``

const lower = (email: string) => email.trim().toLowerCase()
const newId = () => crypto.randomUUID()

interface InvitationRow { id: string; email: string; role: Role; created_sec: string | number }
const toPending = (r: InvitationRow, nowSec: number): PendingInvitation => {
  const expiresSec = Number(r.created_sec) + INVITATION_TTL_SECONDS
  return { id: r.id, email: r.email, role: r.role, expiresSec, expired: nowSec >= expiresSec }
}
/** Whoever does the same thing at the same time waits here until this transaction ends, so what it reads next is still true when it writes. The case of the letters does not count. */
const takeTurn = (tx: Sql, ...what: string[]) => tx.query('SELECT pg_advisory_xact_lock(hashtextextended(lower($1), 0))', [what.join(' ')])
async function insertClub(sql: Pick<Sql, 'query'>, name: string, nowSec: number): Promise<Club> {
  const club = { id: newId(), name: name.trim() }
  await sql.query('INSERT INTO clubs (id, name, created_sec) VALUES ($1, $2, $3)', [club.id, club.name, nowSec])
  return club
}
async function insertInvitation(sql: Pick<Sql, 'query'>, clubId: string, email: string, role: Role, nowSec: number): Promise<PendingInvitation> {
  const row = { id: newId(), email: lower(email), role, created_sec: nowSec }
  await sql.query('INSERT INTO invitations (id, club_id, email, role, created_sec) VALUES ($1, $2, $3, $4, $5)', [row.id, clubId, row.email, role, nowSec])
  return toPending(row, nowSec)
}

export class TalentStore implements AccessStore {
  readonly proposals: ProposalStore
  constructor(private readonly sql: Sql) { this.proposals = new ProposalStore(sql) }

  async migrate(): Promise<void> {
    for (const statement of SCHEMA) await this.sql.query(statement)
  }

  createClub(name: string, nowSec = Math.floor(Date.now() / 1000)): Promise<Club> {
    return insertClub(this.sql, name, nowSec)
  }

  /** A new club with its first administrator invited, both or neither (#1395). With a club of that name nothing is done: it is a request sent twice, not another club. */
  openClub(name: string, adminEmail: string, nowSec: number): Promise<{ ok: true; club: Club; invitation: PendingInvitation } | { ok: false; reason: 'exists' }> {
    return this.sql.transaction(async tx => {
      await takeTurn(tx, 'club', name.trim())
      if ((await tx.query('SELECT 1 FROM clubs WHERE lower(name) = lower($1)', [name.trim()])).rows.length) return { ok: false, reason: 'exists' }
      const club = await insertClub(tx, name, nowSec)
      return { ok: true, club, invitation: await insertInvitation(tx, club.id, adminEmail, 'admin', nowSec) }
    })
  }

  async getClub(id: string): Promise<Club | null> {
    return (await this.sql.query<Club>('SELECT id, name FROM clubs WHERE id = $1', [id])).rows[0] ?? null
  }

  async listClubs(): Promise<Club[]> {
    return (await this.sql.query<Club>('SELECT id, name FROM clubs ORDER BY name, id')).rows
  }

  /** Every club for the administrator of the project (#1395). One statement: one snapshot. */
  async clubsOverview(nowSec: number): Promise<ClubOverview[]> {
    const { rows } = await this.sql.query<Club & Pick<ClubOverview, 'members' | 'admins' | 'access'> & { invited: InvitationRow[] }>(
      `SELECT c.id, c.name, m.members, m.admins, m.members > 0 OR i.open > 0 AS access, i.invited
       FROM clubs c
       CROSS JOIN LATERAL (SELECT count(*)::int AS members, (count(*) FILTER (WHERE role = 'admin'))::int AS admins FROM memberships WHERE club_id = c.id) m
       CROSS JOIN LATERAL (SELECT count(*) AS open, COALESCE(jsonb_agg(jsonb_build_object('id', id, 'email', email, 'role', role, 'created_sec', created_sec) ORDER BY created_sec, id) FILTER (WHERE role = 'admin'), '[]'::jsonb) AS invited
                           FROM invitations WHERE club_id = c.id AND used_sec IS NULL) i
       ORDER BY c.name, c.id`)
    return rows.map(({ invited, ...club }) => ({ ...club, invitations: invited.map(r => toPending(r, nowSec)) }))
  }

  /** The ids of the clubs with access to the data (#1375): somebody belongs to them, or is invited and has not come yet. A club nobody is in any more has left (#1376): its row stays, because the decisions it
   * proposed go with it. */
  async clubsWithAccess(): Promise<string[]> {
    return (await this.sql.query<{ id: string }>('SELECT club_id AS id FROM memberships UNION SELECT club_id FROM invitations WHERE used_sec IS NULL ORDER BY id')).rows.map(r => r.id)
  }

  /** Invite somebody to a club. It takes the place of the one they had not used, so inviting again renews it and no other stays open (#1395). Who is in the club already is not invited; that they are in ANOTHER one is
   *  not said, because it is nothing the club may know: their invitation just stays unused. */
  invite(clubId: string, email: string, role: Role, nowSec: number): Promise<Invited> {
    return this.sql.transaction(async tx => {
      await takeTurn(tx, 'invitation', clubId, lower(email))
      const inside = await tx.query('SELECT 1 FROM memberships m JOIN persons p ON p.id = m.person_id WHERE m.club_id = $1 AND lower(p.email) = $2', [clubId, lower(email)])
      if (inside.rows.length) return { ok: false, reason: 'member' }
      await tx.query('DELETE FROM invitations WHERE club_id = $1 AND email = $2 AND used_sec IS NULL', [clubId, lower(email)])
      return { ok: true, invitation: await insertInvitation(tx, clubId, email, role, nowSec) }
    })
  }

  /** The invitations of a club that nobody has used, the expired ones too (they can be renewed or withdrawn). */
  async listInvitations(clubId: string, nowSec: number): Promise<PendingInvitation[]> {
    const { rows } = await this.sql.query<InvitationRow>('SELECT id, email, role, created_sec FROM invitations WHERE club_id = $1 AND used_sec IS NULL ORDER BY created_sec, id', [clubId])
    return rows.map(r => toPending(r, nowSec))
  }

  /** Withdraw an invitation nobody has used. Whether there was one: who came in with it is a member, and that is ``removeMember``. */
  async withdrawInvitation(clubId: string, id: string): Promise<boolean> {
    return (await this.sql.query('DELETE FROM invitations WHERE club_id = $1 AND id = $2 AND used_sec IS NULL RETURNING id', [clubId, id])).rows.length > 0
  }

  /** The person of a ``sub`` with their membership, read now (the access check of every request). */
  async findPerson(sub: string): Promise<StoredPerson | null> {
    const { rows } = await this.sql.query<{ id: string; project_admin: boolean; club_id: string | null; role: Role | null }>(
      'SELECT p.id, p.project_admin, m.club_id, m.role FROM persons p LEFT JOIN memberships m ON m.person_id = p.id WHERE p.sub = $1', [sub])
    const row = rows[0]
    if (!row) return null
    return { id: row.id, projectAdmin: row.project_admin, membership: row.club_id && row.role ? { clubId: row.club_id, role: row.role } : null }
  }

  /** The person enters with the open invitation of their email: the latest one, unused and within its seven days. Only when Google is authoritative for the email (an email another person may own today
   * does not inherit an invitation, review of #1361). Everything or nothing (one transaction); the invitation is spent with ``used_sec IS NULL`` as a condition, so two logins at once cannot both use it. */
  async joinWithInvitation(who: Who, nowSec: number): Promise<Joined> {
    if (!who.emailAuthoritative) return { ok: false, reason: 'unverified' }
    try {
      return await this.sql.transaction(async tx => {
        const open = (await tx.query<{ id: string; club_id: string; email: string; role: Role; created_sec: string }>(
          'SELECT id, club_id, email, role, created_sec FROM invitations WHERE email = $1 AND used_sec IS NULL ORDER BY created_sec DESC, id LIMIT 1', [lower(who.email)])).rows[0]
        if (!open) return { ok: false, reason: 'none' } as const
        const accepted = acceptInvitation({ email: open.email, clubId: open.club_id, role: open.role, createdSec: Number(open.created_sec) }, who, nowSec)
        if (!accepted.ok) return { ok: false, reason: accepted.reason === 'expired' ? 'expired' : 'none' } as const
        const person = (await tx.query<{ id: string }>(
          `INSERT INTO persons (id, sub, email, name, created_sec) VALUES ($1, $2, $3, $4, $5)
           ON CONFLICT (sub) DO UPDATE SET email = EXCLUDED.email, name = COALESCE(EXCLUDED.name, persons.name) RETURNING id`, [newId(), who.sub, who.email.trim(), who.name ?? null, nowSec])).rows[0]
        const spent = await tx.query('UPDATE invitations SET used_sec = $2, used_by = $3 WHERE id = $1 AND used_sec IS NULL RETURNING id', [open.id, nowSec, person.id])
        if (!spent.rows.length) throw new Rollback('none')                                          // another login spent it first
        if ((await tx.query('SELECT 1 FROM memberships WHERE person_id = $1', [person.id])).rows.length) throw new Rollback('member')
        await tx.query('INSERT INTO memberships (person_id, club_id, role, created_sec) VALUES ($1, $2, $3, $4)', [person.id, accepted.clubId, accepted.role, nowSec])
        return { ok: true, clubId: accepted.clubId, role: accepted.role } as const
      })
    } catch (error) {
      if (error instanceof Rollback) return { ok: false, reason: error.message as 'none' | 'member' }
      throw error
    }
  }

  /** The people of the deploy's list (``TALENT_ADMIN_EMAILS``) are administrators of the project when they come in with that email AND Google is authoritative for it; they need no club. */
  async ensureProjectAdmin(who: Who, adminEmails: string[], nowSec = Math.floor(Date.now() / 1000)): Promise<boolean> {
    if (!who.emailAuthoritative || !adminEmails.map(lower).includes(lower(who.email))) return false
    await this.sql.query(
      `INSERT INTO persons (id, sub, email, name, project_admin, created_sec) VALUES ($1, $2, $3, $4, true, $5)
       ON CONFLICT (sub) DO UPDATE SET project_admin = true, email = EXCLUDED.email`, [newId(), who.sub, who.email.trim(), who.name ?? null, nowSec])
    return true
  }

  async listMembers(clubId: string): Promise<Member[]> {
    const { rows } = await this.sql.query<{ person_id: string; email: string; name: string | null; role: Role }>(
      'SELECT m.person_id, p.email, p.name, m.role FROM memberships m JOIN persons p ON p.id = m.person_id WHERE m.club_id = $1 ORDER BY p.email', [clubId])
    return rows.map(r => ({ personId: r.person_id, email: r.email, name: r.name, role: r.role }))
  }

  async changeRole(clubId: string, personId: string, role: Role): Promise<boolean> {
    return (await this.sql.query('UPDATE memberships SET role = $3 WHERE club_id = $1 AND person_id = $2 RETURNING person_id', [clubId, personId, role])).rows.length > 0
  }

  /** Out of the club, with no way back in: an invitation of the club to them that was left unused goes too (#1395). */
  removeMember(clubId: string, personId: string): Promise<boolean> {
    return this.sql.transaction(async tx => {
      if (!(await tx.query('DELETE FROM memberships WHERE club_id = $1 AND person_id = $2 RETURNING person_id', [clubId, personId])).rows.length) return false
      await tx.query('DELETE FROM invitations WHERE club_id = $1 AND used_sec IS NULL AND email = (SELECT lower(email) FROM persons WHERE id = $2)', [clubId, personId])
      return true
    })
  }

  /** RGPD: the person, their membership and every invitation to their email, gone. */
  async deletePerson(personId: string): Promise<void> {
    await this.sql.transaction(async tx => {
      const email = (await tx.query<{ email: string }>('SELECT email FROM persons WHERE id = $1', [personId])).rows[0]?.email
      if (email) await tx.query('DELETE FROM invitations WHERE email = $1', [lower(email)])
      await tx.query('DELETE FROM persons WHERE id = $1', [personId])                                  // the membership and the invitations it used (any email) go with it (ON DELETE CASCADE)
    })
  }

  async exportClub(clubId: string): Promise<{ club: Club | null; members: Member[]; invitations: Array<Record<string, unknown>> }> {
    const club = (await this.sql.query<Club>('SELECT id, name FROM clubs WHERE id = $1', [clubId])).rows[0] ?? null
    const invitations = (await this.sql.query('SELECT id, email, role, created_sec, used_sec FROM invitations WHERE club_id = $1 ORDER BY created_sec, id', [clubId])).rows
    return { club, members: await this.listMembers(clubId), invitations }
  }

  /** One more hit on a bucket in its window; the number of hits so far, this one included (one atomic statement: concurrent requests cannot both read the same count). A new window sweeps the ones older than a day. */
  async hit(bucket: string, windowStart: number, nowSec: number): Promise<number> {
    const { rows } = await this.sql.query<{ hits: number }>(
      'INSERT INTO rate_limits (bucket, window_start, hits) VALUES ($1, $2, 1) ON CONFLICT (bucket, window_start) DO UPDATE SET hits = rate_limits.hits + 1 RETURNING hits', [bucket, windowStart])
    if (rows[0].hits === 1) await this.sql.query('DELETE FROM rate_limits WHERE window_start < $1', [nowSec - 86_400])
    return Number(rows[0].hits)
  }

  async rateLimitRows(): Promise<Array<{ bucket: string; window_start: string; hits: number }>> {
    return (await this.sql.query<{ bucket: string; window_start: string; hits: number }>('SELECT bucket, window_start, hits FROM rate_limits ORDER BY bucket, window_start')).rows
  }

  /** The whole database as JSON, for the cold backup (decision 3 of #895: export complete). ONE statement: one snapshot, so no membership is exported without its person. */
  async exportAll(): Promise<Record<string, Array<Record<string, unknown>>>> {
    const table = (name: string, order: string) => `'${name}', (SELECT COALESCE(jsonb_agg(to_jsonb(t) ORDER BY ${order}), '[]'::jsonb) FROM ${name} t)`
    const { rows } = await this.sql.query<{ dump: Record<string, Array<Record<string, unknown>>> }>(
      `SELECT jsonb_build_object(${[table('clubs', 't.id'), table('invitations', 't.id'), table('link_proposals', 't.id'), table('memberships', 't.person_id'), table('persons', 't.id')].join(', ')}) AS dump`)
    return rows[0].dump
  }

  /** Restore a cold backup (``exportAll``) into an EMPTY database, in one transaction and in the order of the foreign keys; it never merges with what is there. */
  async restore(dump: Record<string, Array<Record<string, unknown>>>): Promise<void> {
    await this.sql.transaction(async tx => {
      if ((await tx.query('SELECT 1 FROM clubs UNION ALL SELECT 1 FROM persons LIMIT 1')).rows.length) throw new Error('the database is not empty: a restore never merges')
      for (const table of ['clubs', 'persons', 'memberships', 'invitations', 'link_proposals']) {
        await tx.query(`INSERT INTO ${table} SELECT * FROM jsonb_populate_recordset(NULL::${table}, $1::jsonb)`, [JSON.stringify(dump[table] ?? [])])
      }
    })
  }
}
