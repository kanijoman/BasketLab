// The store of the staff (#986): clubs, people, memberships and invitations over a ``Sql`` (Neon in production, PGlite in the tests). It implements the ``AccessStore`` of the auth core: the membership is
// read from the database on every request (#985, invariant 4). Every operation of a club takes its ``clubId`` and filters by it (invariant 3); it comes from the session, never from the request.
import type { AccessStore, Role, StoredPerson } from '../auth/access'
import { acceptInvitation } from '../auth/invitation'
import type { Identity } from '../auth/idToken'
import { SCHEMA } from './schema'
import type { Sql } from './sql'

export interface Club { id: string; name: string }
export interface Member { personId: string; email: string; name: string | null; role: Role }
export type Joined = { ok: true; clubId: string; role: Role } | { ok: false; reason: 'none' | 'expired' | 'member' }
type Who = Pick<Identity, 'sub' | 'email'> & { name?: string }
const lower = (email: string) => email.trim().toLowerCase()
const newId = () => crypto.randomUUID()

export class TalentStore implements AccessStore {
  constructor(private readonly sql: Sql) {}

  async migrate(): Promise<void> {
    for (const statement of SCHEMA) await this.sql.query(statement)
  }

  async createClub(name: string, nowSec = Math.floor(Date.now() / 1000)): Promise<Club> {
    const club = { id: newId(), name: name.trim() }
    await this.sql.query('INSERT INTO clubs (id, name, created_sec) VALUES ($1, $2, $3)', [club.id, club.name, nowSec])
    return club
  }

  async listClubs(): Promise<Club[]> {
    return (await this.sql.query<Club>('SELECT id, name FROM clubs ORDER BY name, id')).rows
  }

  async invite(clubId: string, email: string, role: Role, nowSec: number): Promise<string> {
    const id = newId()
    await this.sql.query('INSERT INTO invitations (id, club_id, email, role, created_sec) VALUES ($1, $2, $3, $4, $5)', [id, clubId, lower(email), role, nowSec])
    return id
  }

  /** The person of a ``sub`` with their membership, read now (the access check of every request). */
  async findPerson(sub: string): Promise<StoredPerson | null> {
    const { rows } = await this.sql.query<{ id: string; project_admin: boolean; club_id: string | null; role: Role | null }>(
      'SELECT p.id, p.project_admin, m.club_id, m.role FROM persons p LEFT JOIN memberships m ON m.person_id = p.id WHERE p.sub = $1', [sub])
    const row = rows[0]
    if (!row) return null
    return { id: row.id, projectAdmin: row.project_admin, membership: row.club_id && row.role ? { clubId: row.club_id, role: row.role } : null }
  }

  /** The person enters with the open invitation of their VERIFIED email (the caller checked ``email_verified``): the latest one, unused and within its seven days. Everything or nothing (one transaction). */
  async joinWithInvitation(who: Who, nowSec: number): Promise<Joined> {
    return this.sql.transaction(async tx => {
      const open = (await tx.query<{ id: string; club_id: string; email: string; role: Role; created_sec: string }>(
        'SELECT id, club_id, email, role, created_sec FROM invitations WHERE email = $1 AND used_sec IS NULL ORDER BY created_sec DESC, id LIMIT 1', [lower(who.email)])).rows[0]
      if (!open) return { ok: false, reason: 'none' } as const
      const accepted = acceptInvitation({ email: open.email, clubId: open.club_id, role: open.role, createdSec: Number(open.created_sec) }, who, nowSec)
      if (!accepted.ok) return { ok: false, reason: accepted.reason === 'expired' ? 'expired' : 'none' } as const
      const person = (await tx.query<{ id: string }>(
        `INSERT INTO persons (id, sub, email, name, created_sec) VALUES ($1, $2, $3, $4, $5)
         ON CONFLICT (sub) DO UPDATE SET email = EXCLUDED.email, name = COALESCE(EXCLUDED.name, persons.name) RETURNING id`, [newId(), who.sub, who.email.trim(), who.name ?? null, nowSec])).rows[0]
      if ((await tx.query('SELECT 1 FROM memberships WHERE person_id = $1', [person.id])).rows.length) return { ok: false, reason: 'member' } as const
      await tx.query('INSERT INTO memberships (person_id, club_id, role, created_sec) VALUES ($1, $2, $3, $4)', [person.id, accepted.clubId, accepted.role, nowSec])
      await tx.query('UPDATE invitations SET used_sec = $2 WHERE id = $1', [open.id, nowSec])
      return { ok: true, clubId: accepted.clubId, role: accepted.role } as const
    })
  }

  /** The people of the deploy's list (``TALENT_ADMIN_EMAILS``) are administrators of the project when they come in with that VERIFIED email; they need no club. */
  async ensureProjectAdmin(who: Who, adminEmails: string[], nowSec = Math.floor(Date.now() / 1000)): Promise<boolean> {
    if (!adminEmails.map(lower).includes(lower(who.email))) return false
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

  async removeMember(clubId: string, personId: string): Promise<boolean> {
    return (await this.sql.query('DELETE FROM memberships WHERE club_id = $1 AND person_id = $2 RETURNING person_id', [clubId, personId])).rows.length > 0
  }

  /** RGPD: the person, their membership and every invitation to their email, gone. */
  async deletePerson(personId: string): Promise<void> {
    await this.sql.transaction(async tx => {
      const email = (await tx.query<{ email: string }>('SELECT email FROM persons WHERE id = $1', [personId])).rows[0]?.email
      if (email) await tx.query('DELETE FROM invitations WHERE email = $1', [lower(email)])
      await tx.query('DELETE FROM persons WHERE id = $1', [personId])                                  // the membership goes with it (ON DELETE CASCADE)
    })
  }

  async exportClub(clubId: string): Promise<{ club: Club | null; members: Member[]; invitations: Array<Record<string, unknown>> }> {
    const club = (await this.sql.query<Club>('SELECT id, name FROM clubs WHERE id = $1', [clubId])).rows[0] ?? null
    const invitations = (await this.sql.query('SELECT id, email, role, created_sec, used_sec FROM invitations WHERE club_id = $1 ORDER BY created_sec, id', [clubId])).rows
    return { club, members: await this.listMembers(clubId), invitations }
  }

  /** The whole database as JSON, for the cold backup (decision 3 of #895: export complete). */
  async exportAll(): Promise<Record<string, Array<Record<string, unknown>>>> {
    const out: Record<string, Array<Record<string, unknown>>> = {}
    for (const table of ['clubs', 'persons', 'memberships', 'invitations']) out[table] = (await this.sql.query(`SELECT * FROM ${table} ORDER BY 1`)).rows
    return out
  }
}
