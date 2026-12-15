// @vitest-environment node
import { describe, expect, it } from 'vitest'
import { memorySql } from '../../test/pgliteSql'
import { TalentStore } from '../store/talentStore'
import { backupName, decryptBackup, encryptBackup, pruneBackups, restoreAll } from './backup'

/** The cold backup of the staff database (#1367): complete, encrypted before it leaves the runner, restorable, and kept for a bounded time. */
const NOW = 1_800_000_000
const ana = { sub: 'g-ana', email: 'ana@club.es', name: 'Ana', emailAuthoritative: true }

async function populated(): Promise<TalentStore> {
  const store = new TalentStore(await memorySql())
  await store.migrate()
  const club = await store.createClub('Club A', NOW)
  await store.invite(club.id, ana.email, 'analista', NOW)
  await store.joinWithInvitation(ana, NOW + 60)
  await store.invite(club.id, 'otra@club.es', 'lector', NOW + 70)                      // an invitation nobody used
  const personId = (await store.findPerson(ana.sub))!.id
  const proposal = await store.proposals.propose(club.id, personId, { source: 'fbcyl', external: 'fbcyl:1', feb: 'feb:1', status: 'linked', reason: 'mismo club' }, NOW + 80)
  await store.proposals.resolve((proposal as { id: string }).id, personId, 'applied', NOW + 90)
  await store.proposals.propose(club.id, personId, { source: 'fbcyl', external: 'fbcyl:2', feb: 'feb:2', status: 'rejected', reason: 'otro año' }, NOW + 95)
  return store
}

describe('the encrypted copy (#1367)', () => {
  it('opens with the passphrase and with nothing else; two copies of the same text are not equal bytes', () => {
    const text = JSON.stringify({ persons: [{ email: 'ana@club.es' }] })
    const one = encryptBackup(text, 'a long passphrase')
    expect(decryptBackup(one, 'a long passphrase')).toBe(text)
    expect(one.includes(Buffer.from('ana@club.es'))).toBe(false)                            // no personal data in the clear
    expect(Buffer.compare(one, encryptBackup(text, 'a long passphrase'))).not.toBe(0)
    expect(() => decryptBackup(one, 'another passphrase')).toThrow()
  })

  it.each([
    ['a flipped byte', (b: Buffer) => { const c = Buffer.from(b); c[c.length - 1] ^= 1; return c }],
    ['a truncated file', (b: Buffer) => b.subarray(0, b.length - 5)],
    ['something that is not a copy', () => Buffer.from('hello')],
  ])('refuses %s instead of returning damaged data', (_name, damage) => {
    expect(() => decryptBackup(damage(encryptBackup('{"a":1}', 'passphrase long enough')), 'passphrase long enough')).toThrow()
  })

  it('refuses a passphrase too short to protect emails', () => {
    expect(() => encryptBackup('{}', 'short')).toThrow(/passphrase/i)
  })
})

describe('restoring the copy (#1367: the restore test the issue asks for)', () => {
  it('a copy restored into an empty database gives the same database, proposals and unused invitations included', async () => {
    const source = await populated()
    const copy = decryptBackup(encryptBackup(JSON.stringify(await source.exportAll()), 'a long passphrase'), 'a long passphrase')
    const target = new TalentStore(await memorySql())
    await target.migrate()
    await restoreAll(target, JSON.parse(copy))
    expect(await target.exportAll()).toEqual(await source.exportAll())
    expect(await target.findPerson(ana.sub)).not.toBeNull()                              // the access works again
    expect(await target.proposals.appliedDecisions()).toEqual(await source.proposals.appliedDecisions())
  }, 30_000)

  it('refuses to restore over a database that already has data (a restore never merges)', async () => {
    const source = await populated()
    await expect(restoreAll(source, await source.exportAll())).rejects.toThrow(/not empty/i)
  }, 30_000)

  it('a person deleted before the copy is not in it, and a person deleted after is still in it (the trace is bounded by the retention)', async () => {
    const store = await populated()
    const before = JSON.stringify(await store.exportAll())
    await store.deletePerson((await store.findPerson(ana.sub))!.id)
    expect(JSON.stringify(await store.exportAll())).not.toContain('ana@club.es')
    expect(before).toContain('ana@club.es')
  }, 30_000)
})

describe('the names and the retention of the copies (#1367)', () => {
  it('a copy is named by its day', () => {
    expect(backupName(new Date('2026-12-15T06:31:00Z'))).toBe('talent-2026-12-15.bin')
  })

  const day = (offset: number) => backupName(new Date(Date.UTC(2026, 11, 15) - offset * 86_400_000))

  it('keeps the last 30 days and the first copy of each of the last 12 months; the rest goes', () => {
    const names = Array.from({ length: 400 }, (_, i) => day(i))
    const { keep, remove } = pruneBackups(names, new Date('2026-12-15T06:30:00Z'))
    expect(keep).toContain('talent-2026-12-15.bin')
    expect(keep).toContain('talent-2026-11-16.bin')                                         // the 30th day (today included)
    expect(remove).toContain('talent-2026-11-15.bin')                                       // the 31st and not the first of its month
    expect(remove).toContain('talent-2026-11-10.bin')                                       // 35 days back and not the first of its month
    expect(keep).toContain('talent-2026-11-01.bin')                                         // the first of its month
    expect(keep).toContain('talent-2026-01-01.bin')
    expect(remove).toContain('talent-2025-12-01.bin')                                       // 13 months back
    expect(keep.length).toBe(30 + 11)                                                        // 30 dailies + the first of each earlier month of the 12 (December's is already a daily)
    expect(new Set([...keep, ...remove]).size).toBe(names.length)
  })

  it('never removes a name it does not know (a README, another file of the folder) and keeps a month that starts late', () => {
    const { keep, remove } = pruneBackups(['README.md', 'talent-2026-03-02.bin', 'talent-2026-03-20.bin', 'talent-2026-12-14.bin'], new Date('2026-12-15T06:30:00Z'))
    expect(remove).toEqual(['talent-2026-03-20.bin'])
    expect(keep).toEqual(expect.arrayContaining(['talent-2026-03-02.bin', 'talent-2026-12-14.bin']))
    expect([...keep, ...remove]).not.toContain('README.md')
  })

  it('with nothing in the folder there is nothing to remove', () => {
    expect(pruneBackups([], new Date())).toEqual({ keep: [], remove: [] })
  })
})
