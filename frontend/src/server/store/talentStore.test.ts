// @vitest-environment node
import { beforeEach, describe, expect, it } from 'vitest'
import { memorySql } from '../../test/pgliteSql'
import { TalentStore } from './talentStore'

const NOW = 1_800_000_000
const ana = { sub: 'g-ana', email: 'ana@club.es', name: 'Ana', emailAuthoritative: true }
const bea = { sub: 'g-bea', email: 'bea@otro.es', name: 'Bea', emailAuthoritative: true }
const DAY = 24 * 3600

let store: TalentStore
beforeEach(async () => {
  store = new TalentStore(await memorySql())
  await store.migrate()
})

async function member(identity: { sub: string; email: string; name?: string; emailAuthoritative: boolean }, clubName: string, role: 'lector' | 'analista' | 'admin' = 'analista') {
  const club = (await store.listClubs()).find(c => c.name === clubName) ?? (await store.createClub(clubName))
  await store.invite(club.id, identity.email, role, NOW)
  const joined = await store.joinWithInvitation(identity, NOW + 60)
  return { club, joined }
}

describe('the store of the staff (#986)', () => {
  it('the migration can run twice (every deploy runs it)', async () => {
    await store.migrate()
    expect(await store.listClubs()).toEqual([])
  })

  it('an invited person joins with the email of the invitation and is found by their sub with club and role', async () => {
    const { club, joined } = await member(ana, 'Club A', 'admin')
    expect(joined).toEqual({ ok: true, clubId: club.id, role: 'admin' })
    const found = await store.findPerson('g-ana')
    expect(found).toMatchObject({ projectAdmin: false, membership: { clubId: club.id, role: 'admin' } })
  })

  it('nobody joins without an invitation, with another email, twice with the same invitation, or after seven days', async () => {
    const club = await store.createClub('Club A')
    expect(await store.joinWithInvitation(ana, NOW)).toEqual({ ok: false, reason: 'none' })
    await store.invite(club.id, 'ana@club.es', 'lector', NOW)
    expect(await store.joinWithInvitation(bea, NOW + 5)).toEqual({ ok: false, reason: 'none' })
    expect(await store.joinWithInvitation(ana, NOW + 7 * DAY)).toEqual({ ok: false, reason: 'expired' })
    expect((await store.joinWithInvitation({ ...ana, email: ' ANA@club.es ' }, NOW + 5)).ok).toBe(true)            // the email in any case
    expect(await store.findPerson('g-ana')).not.toBeNull()
    expect(await store.joinWithInvitation({ sub: 'g-other', email: 'ana@club.es', emailAuthoritative: true }, NOW + 6)).toEqual({ ok: false, reason: 'none' })   // used: another person with the same email cannot reuse it
  })

  it('a person already in a club does not join another one with a second invitation (one club per person)', async () => {
    await member(ana, 'Club A')
    const b = await store.createClub('Club B')
    await store.invite(b.id, 'ana@club.es', 'admin', NOW + 100)
    expect(await store.joinWithInvitation(ana, NOW + 120)).toEqual({ ok: false, reason: 'member' })
  })

  it('what a club does never reaches another one: the members, the role changes and the removals are filtered by club', async () => {
    const a = (await member(ana, 'Club A', 'admin')).club
    const b = (await member(bea, 'Club B', 'admin')).club
    const personA = (await store.findPerson('g-ana'))!.id
    expect((await store.listMembers(a.id)).map(m => m.email)).toEqual(['ana@club.es'])
    expect(await store.changeRole(b.id, personA, 'lector')).toBe(false)                                         // Club B cannot touch Ana
    expect(await store.removeMember(b.id, personA)).toBe(false)
    expect((await store.findPerson('g-ana'))!.membership).toMatchObject({ clubId: a.id, role: 'admin' })
    expect(await store.changeRole(a.id, personA, 'lector')).toBe(true)
    expect((await store.findPerson('g-ana'))!.membership?.role).toBe('lector')
  })

  it('a person removed from the club has no membership at once and can be invited again', async () => {
    const { club } = await member(ana, 'Club A')
    const id = (await store.findPerson('g-ana'))!.id
    expect(await store.removeMember(club.id, id)).toBe(true)
    expect((await store.findPerson('g-ana'))!.membership).toBeNull()
    await store.invite(club.id, 'ana@club.es', 'lector', NOW + 200)
    expect((await store.joinWithInvitation(ana, NOW + 210)).ok).toBe(true)
  })

  it('deleting a person erases the email, the name and the sub everywhere (RGPD)', async () => {
    await member(ana, 'Club A')
    const id = (await store.findPerson('g-ana'))!.id
    await store.deletePerson(id)
    expect(await store.findPerson('g-ana')).toBeNull()
    const dump = JSON.stringify(await store.exportAll())
    expect(dump).not.toMatch(/ana@club\.es|g-ana|"Ana"/)
  })

  it('the administrator of the project comes from the verified emails the deploy lists, with no club', async () => {
    expect(await store.ensureProjectAdmin(ana, ['Ana@Club.es', 'other@x.es'])).toBe(true)
    expect(await store.findPerson('g-ana')).toMatchObject({ projectAdmin: true, membership: null })
    expect(await store.ensureProjectAdmin(bea, ['ana@club.es'])).toBe(false)
    expect(await store.findPerson('g-bea')).toBeNull()
  })

  it('the export of a club has its members and nobody else\'s', async () => {
    const a = (await member(ana, 'Club A')).club
    await member(bea, 'Club B')
    const dump = await store.exportClub(a.id)
    expect(JSON.stringify(dump)).toContain('ana@club.es')
    expect(JSON.stringify(dump)).not.toContain('bea@otro.es')
  })

  it('the SQL is parameterised: a name with quotes is data, not code', async () => {
    const club = await store.createClub("Club '; DROP TABLE clubs; --")
    expect((await store.listClubs()).map(c => c.name)).toContain("Club '; DROP TABLE clubs; --")
    expect(club.id).toBeTruthy()
  })
  it('Google must be authoritative for the email: an email that only says "verified" (another owner today) neither joins nor makes an administrator (review of #1361)', async () => {
    const club = await store.createClub('Club A')
    await store.invite(club.id, 'ana@club.es', 'admin', NOW)
    expect(await store.joinWithInvitation({ ...ana, emailAuthoritative: false }, NOW + 5)).toEqual({ ok: false, reason: 'unverified' })
    expect(await store.ensureProjectAdmin({ ...ana, emailAuthoritative: false }, ['ana@club.es'])).toBe(false)
    expect(await store.findPerson('g-ana')).toBeNull()
    expect((await store.joinWithInvitation(ana, NOW + 6)).ok).toBe(true)                                         // the invitation was not spent by the refused attempt
  })

  it('two logins at once with the same invitation create ONE membership (the consumption is conditional on it being unused)', async () => {
    const club = await store.createClub('Club A')
    await store.invite(club.id, 'ana@club.es', 'analista', NOW)
    const results = await Promise.all([store.joinWithInvitation(ana, NOW + 5), store.joinWithInvitation({ ...ana, sub: 'g-ana-2' }, NOW + 5)])
    expect(results.filter(r => r.ok)).toHaveLength(1)
    expect(await store.listMembers(club.id)).toHaveLength(1)
  })

  it('a person who came back with another email leaves no trace of the old one when deleted (the used invitation is bound to the person)', async () => {
    const { club } = await member(ana, 'Club A')
    const id = (await store.findPerson('g-ana'))!.id
    await store.removeMember(club.id, id)
    await store.invite(club.id, 'ana@nuevo.es', 'lector', NOW + 100)
    expect((await store.joinWithInvitation({ ...ana, email: 'ana@nuevo.es' }, NOW + 110)).ok).toBe(true)
    await store.deletePerson(id)
    expect(JSON.stringify(await store.exportAll())).not.toMatch(/ana@club\.es|ana@nuevo\.es/)
  })

  it('the full export has the four tables, from one statement (one snapshot)', async () => {
    await member(ana, 'Club A')
    const dump = await store.exportAll()
    expect(Object.keys(dump).sort()).toEqual(['clubs', 'invitations', 'link_proposals', 'memberships', 'persons'])
    expect(dump.memberships).toHaveLength(1)
  })
})
