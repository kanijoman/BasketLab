// @vitest-environment node
import { beforeEach, describe, expect, it } from 'vitest'
import { memorySql } from '../../test/pgliteSql'
import { TalentStore } from './talentStore'

/** The proposals of identity links (#980) and their moderation (#898): an analyst PROPOSES, the administrator of the project APPLIES; what is applied is what the pipeline reads (`decisions/links.json`). */
const NOW = 1_800_000_000
const ana = { sub: 'g-ana', email: 'ana@club.es', name: 'Ana', emailAuthoritative: true }
const bea = { sub: 'g-bea', email: 'bea@otro.es', name: 'Bea', emailAuthoritative: true }
const owner = { sub: 'g-owner', email: 'owner@basketlab.es', name: 'Owner', emailAuthoritative: true }

let store: TalentStore
beforeEach(async () => {
  store = new TalentStore(await memorySql())
  await store.migrate()
})

async function member(identity: typeof ana, clubName: string) {
  const club = (await store.listClubs()).find(c => c.name === clubName) ?? (await store.createClub(clubName))
  await store.invite(club.id, identity.email, 'analista', NOW)
  await store.joinWithInvitation(identity, NOW + 60)
  return { club, personId: (await store.findPerson(identity.sub))!.id }
}
async function admin() {
  await store.ensureProjectAdmin(owner, [owner.email], NOW)
  return (await store.findPerson(owner.sub))!.id
}
const link = { source: 'fbcyl' as const, external: 'fbcyl:uuid-1', feb: 'feb:101', status: 'linked' as const, reason: 'mismo club y fecha de nacimiento' }

describe('proposals of identity links (#980)', () => {
  it('an analyst proposes and the club sees it pending, with who proposed it', async () => {
    const a = await member(ana, 'Club A')
    const proposed = await store.proposals.propose(a.club.id, a.personId, link, NOW + 100)
    expect(proposed).toMatchObject({ ok: true })
    expect(await store.proposals.listForClub(a.club.id)).toEqual([expect.objectContaining({ ...link, state: 'pending', proposedBy: 'ana@club.es', clubName: 'Club A' })])
  })

  it('the same pending proposal twice is refused (no double click doubles the queue) but a different one is accepted', async () => {
    const a = await member(ana, 'Club A')
    await store.proposals.propose(a.club.id, a.personId, link, NOW)
    expect(await store.proposals.propose(a.club.id, a.personId, link, NOW + 1)).toEqual({ ok: false, reason: 'duplicate' })
    expect((await store.proposals.propose(a.club.id, a.personId, { ...link, feb: 'feb:102' }, NOW + 2)).ok).toBe(true)
  })

  it('a club sees only its proposals and the administrator of the project sees all of them (invariant 3 of #895)', async () => {
    const a = await member(ana, 'Club A')
    const b = await member(bea, 'Club B')
    await store.proposals.propose(a.club.id, a.personId, link, NOW)
    await store.proposals.propose(b.club.id, b.personId, { ...link, external: 'fbcyl:uuid-2' }, NOW + 1)
    expect((await store.proposals.listForClub(a.club.id)).map(p => p.external)).toEqual(['fbcyl:uuid-1'])
    expect((await store.proposals.listPending()).map(p => p.external)).toEqual(['fbcyl:uuid-1', 'fbcyl:uuid-2'])
  })

  it('a removed person leaves their proposals anonymous (RGPD): the proposal stays, the email does not', async () => {
    const a = await member(ana, 'Club A')
    await store.proposals.propose(a.club.id, a.personId, link, NOW)
    await store.deletePerson(a.personId)
    expect(await store.proposals.listForClub(a.club.id)).toEqual([expect.objectContaining({ proposedBy: null })])
    expect(JSON.stringify(await store.exportAll())).not.toMatch(/ana@club\.es/)
  })

  it('the cold backup includes the proposals', async () => {
    const a = await member(ana, 'Club A')
    await store.proposals.propose(a.club.id, a.personId, link, NOW)
    expect((await store.exportAll()).link_proposals).toHaveLength(1)
  })
})

describe('the aliases a proposal acknowledges (#1370)', () => {
  it('travel from the proposal to the applied decision, sorted, only when there are some', async () => {
    const a = await member(ana, 'Club A')
    const adminId = await admin()
    const withAliases = (await store.proposals.propose(a.club.id, a.personId, { ...link, aliases: ['feb:9', 'feb:4', 'feb:9'] }, NOW)) as { id: string }
    const plain = (await store.proposals.propose(a.club.id, a.personId, { ...link, external: 'fbcyl:uuid-2', feb: 'feb:7' }, NOW + 1)) as { id: string }
    expect((await store.proposals.listPending()).find(p => p.id === withAliases.id)?.aliases).toEqual(['feb:4', 'feb:9'])
    await store.proposals.resolve(withAliases.id, adminId, 'applied', NOW + 5)
    await store.proposals.resolve(plain.id, adminId, 'applied', NOW + 5)
    const [first, second] = await store.proposals.appliedDecisions()
    expect(first).toMatchObject({ external: 'fbcyl:uuid-1', aliases: ['feb:4', 'feb:9'] })
    expect(second).not.toHaveProperty('aliases')
  })

  it('a copy made before the aliases existed restores (the column is empty, not an error)', async () => {
    const a = await member(ana, 'Club A')
    await store.proposals.propose(a.club.id, a.personId, link, NOW)
    const dump = await store.exportAll()
    for (const row of dump.link_proposals) delete row.aliases
    const target = new TalentStore(await memorySql())
    await target.migrate()
    await target.restore(dump)
    expect((await target.proposals.listPending())[0].aliases).toEqual([])
  })
})

describe('the database itself refuses what the pipeline would refuse (review of #1371: two moderations at once)', () => {
  it('two applied decisions for one pair, or two applied links for one external, cannot both exist even if the check of the code is skipped', async () => {
    const sql = await memorySql()
    const raw = new TalentStore(sql)
    await raw.migrate()
    const club = await raw.createClub('Club A', NOW)
    const insert = (id: string, feb: string, status: string) => sql.query(
      `INSERT INTO link_proposals (id, club_id, source, external, feb, status, reason, created_sec, state) VALUES ($1, $2, 'fbcyl', 'fbcyl:1', $3, $4, 'x', 1, 'applied')`, [id, club.id, feb, status])
    await insert('a', 'feb:1', 'linked')
    await expect(insert('b', 'feb:2', 'linked')).rejects.toThrow()                  // a second staff link for the external
    await expect(insert('c', 'feb:1', 'rejected')).rejects.toThrow()                // the same pair, linked and rejected
    await expect(insert('d', 'feb:1', 'linked')).rejects.toThrow()                  // the same decision twice
    await insert('e', 'feb:3', 'rejected')                                           // a rejection of ANOTHER candidate is fine
  })

  it('a conflict the check did not see (another moderation committed in between) is a conflict, not an error', async () => {
    const a = await member(ana, 'Club A')
    const b = await member(bea, 'Club B')
    const adminId = await admin()
    const one = (await store.proposals.propose(a.club.id, a.personId, link, NOW)) as { id: string }
    const two = (await store.proposals.propose(b.club.id, b.personId, { ...link, feb: 'feb:2' }, NOW + 1)) as { id: string }
    const results = await Promise.all([store.proposals.resolve(one.id, adminId, 'applied', NOW + 5), store.proposals.resolve(two.id, adminId, 'applied', NOW + 5)])
    expect(results.filter(r => r.ok)).toHaveLength(1)
    expect(await store.proposals.appliedDecisions()).toHaveLength(1)
  })
})

describe('moderation of the proposals (#898)', () => {
  it('applying a proposal takes it out of the pending ones and puts it in the decisions, with the club as author (no personal data)', async () => {
    const a = await member(ana, 'Club A')
    const adminId = await admin()
    const { id } = (await store.proposals.propose(a.club.id, a.personId, link, NOW)) as { ok: true; id: string }
    expect(await store.proposals.resolve(id, adminId, 'applied', NOW + 10)).toEqual({ ok: true })
    expect(await store.proposals.listPending()).toEqual([])
    expect(await store.proposals.appliedDecisions()).toEqual([{ source: 'fbcyl', external: 'fbcyl:uuid-1', feb: 'feb:101', status: 'linked', reason: link.reason, by: 'Club A' }])
  })

  it('a dismissed proposal is not a decision, and a resolved one cannot be resolved again', async () => {
    const a = await member(ana, 'Club A')
    const adminId = await admin()
    const { id } = (await store.proposals.propose(a.club.id, a.personId, link, NOW)) as { ok: true; id: string }
    expect(await store.proposals.resolve(id, adminId, 'dismissed', NOW + 10)).toEqual({ ok: true })
    expect(await store.proposals.appliedDecisions()).toEqual([])
    expect(await store.proposals.resolve(id, adminId, 'applied', NOW + 20)).toEqual({ ok: false, reason: 'not_pending' })
    expect(await store.proposals.resolve('nope', adminId, 'applied', NOW + 20)).toEqual({ ok: false, reason: 'not_pending' })
  })

  it('what the pipeline would refuse is refused here: two links for one external, or one pair linked and rejected', async () => {
    const a = await member(ana, 'Club A')
    const b = await member(bea, 'Club B')
    const adminId = await admin()
    const one = (await store.proposals.propose(a.club.id, a.personId, link, NOW)) as { ok: true; id: string }
    const another = (await store.proposals.propose(b.club.id, b.personId, { ...link, feb: 'feb:102' }, NOW + 1)) as { ok: true; id: string }
    const opposite = (await store.proposals.propose(b.club.id, b.personId, { ...link, status: 'rejected' }, NOW + 2)) as { ok: true; id: string }
    await store.proposals.resolve(one.id, adminId, 'applied', NOW + 10)
    expect(await store.proposals.resolve(another.id, adminId, 'applied', NOW + 11)).toEqual({ ok: false, reason: 'conflict' })
    expect(await store.proposals.resolve(opposite.id, adminId, 'applied', NOW + 12)).toEqual({ ok: false, reason: 'conflict' })
    expect((await store.proposals.appliedDecisions()).map(d => d.feb)).toEqual(['feb:101'])
  })

  it('two clubs rejecting the same pair: the second cannot be applied (the file would repeat a decision and the run would stop)', async () => {
    const a = await member(ana, 'Club A')
    const b = await member(bea, 'Club B')
    const adminId = await admin()
    const rejected = { ...link, status: 'rejected' as const }
    const one = (await store.proposals.propose(a.club.id, a.personId, rejected, NOW)) as { ok: true; id: string }
    const twin = (await store.proposals.propose(b.club.id, b.personId, rejected, NOW + 1)) as { ok: true; id: string }
    expect(await store.proposals.resolve(one.id, adminId, 'applied', NOW + 10)).toEqual({ ok: true })
    expect(await store.proposals.resolve(twin.id, adminId, 'applied', NOW + 11)).toEqual({ ok: false, reason: 'conflict' })
    expect(await store.proposals.appliedDecisions()).toHaveLength(1)
  })

  it('the applied decisions are sorted and do not depend on the order they were applied in (the file never changes a byte on a repeat)', async () => {
    const a = await member(ana, 'Club A')
    const adminId = await admin()
    const ids: string[] = []
    for (const [i, external] of ['fbcyl:b', 'fbcyl:a'].entries()) ids.push(((await store.proposals.propose(a.club.id, a.personId, { ...link, external }, NOW + i)) as { id: string }).id)
    for (const id of ids) await store.proposals.resolve(id, adminId, 'applied', NOW + 50)
    expect((await store.proposals.appliedDecisions()).map(d => d.external)).toEqual(['fbcyl:a', 'fbcyl:b'])
  })
})
