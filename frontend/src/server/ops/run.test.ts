// @vitest-environment node
import { mkdtempSync, readdirSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import { memorySql } from '../../test/pgliteSql'
import type { Sql } from '../store/sql'
import { TalentStore } from '../store/talentStore'
import { decryptBackup } from './backup'
import { runOps } from './run'

/** The commands the scheduled action runs (#1369, #1367) against the store: the file of decisions and the encrypted copy with its retention. */
const NOW = 1_800_000_000
const PASS = 'a passphrase of the action'

async function populated(sql?: Sql) {
  const store = new TalentStore(sql ?? (await memorySql()))
  await store.migrate()
  const club = await store.createClub('Club A', NOW)
  await store.invite(club.id, 'ana@club.es', 'analista', NOW)
  await store.joinWithInvitation({ sub: 'g-ana', email: 'ana@club.es', emailAuthoritative: true }, NOW + 1)
  const person = (await store.findPerson('g-ana'))!.id
  const made = (await store.proposals.propose(club.id, person, { source: 'fbcyl', external: 'fbcyl:1', feb: 'feb:1', status: 'linked', reason: 'mismo club' }, NOW + 2)) as { id: string }
  await store.proposals.resolve(made.id, person, 'applied', NOW + 3)
  return store
}
const folder = () => mkdtempSync(join(tmpdir(), 'staff-ops-'))

describe('the commands of the scheduled action (#1369, #1367)', () => {
  it('«links» writes decisions/links.json, and writing it again changes no byte', async () => {
    const store = await populated()
    const out = join(folder(), 'links.json')
    await runOps(['links', out], {}, store)
    const first = readFileSync(out, 'utf-8')
    expect(JSON.parse(first)).toEqual({ format: 1, decisions: [{ source: 'fbcyl', external: 'fbcyl:1', feb: 'feb:1', status: 'linked', reason: 'mismo club', by: 'Club A' }] })
    await runOps(['links', out], {}, store)
    expect(readFileSync(out, 'utf-8')).toBe(first)
  }, 30_000)

  it('«clubs» writes decisions/clubs.json with the ids of the clubs and nothing else: no name, no person (#1375)', async () => {
    const store = await populated()
    await store.invite((await store.createClub('Club B', NOW)).id, 'bea@club.es', 'admin', NOW)              // nobody has come yet: its key has to be there when they do
    const out = join(folder(), 'clubs.json')
    expect(await runOps(['clubs', out], {}, store)).toBe('clubs: 2')
    const first = readFileSync(out, 'utf-8')
    expect(JSON.parse(first)).toEqual({ format: 1, clubs: (await store.listClubs()).map(c => c.id).sort() })
    expect(first).not.toMatch(/Club|ana@/)
    await runOps(['clubs', out], {}, store)
    expect(readFileSync(out, 'utf-8')).toBe(first)
  }, 30_000)

  it('a club leaves when nobody belongs to it and nobody is invited (#1376, the statements of OPERATIONS): it is not in the file, and the decisions it proposed stay', async () => {
    const sql = await memorySql()
    const store = await populated(sql)
    const [club] = await store.listClubs()
    await store.invite(club.id, 'eva@club.es', 'lector', NOW)
    const [clubs, links] = [join(folder(), 'clubs.json'), join(folder(), 'links.json')]
    await sql.query('DELETE FROM memberships WHERE club_id = $1', [club.id])
    await runOps(['clubs', clubs], {}, store)
    expect(JSON.parse(readFileSync(clubs, 'utf-8')).clubs).toEqual([club.id])                                  // somebody is still invited
    await sql.query('DELETE FROM invitations WHERE club_id = $1 AND used_sec IS NULL', [club.id])
    await runOps(['clubs', clubs], {}, store)
    await runOps(['links', links], {}, store)
    expect(JSON.parse(readFileSync(clubs, 'utf-8'))).toEqual({ format: 1, clubs: [] })
    expect(JSON.parse(readFileSync(links, 'utf-8')).decisions).toHaveLength(1)
  }, 30_000)

  it('«backup» writes the encrypted copy of the day, checks that it opens, and prunes the old ones without touching what is not a copy', async () => {
    const store = await populated()
    const dir = folder()
    for (const old of ['talent-2025-01-05.bin', 'talent-2026-06-01.bin', 'README.md']) writeFileSync(join(dir, old), 'x')
    const now = new Date('2026-12-15T06:30:00Z')
    const report = await runOps(['backup', dir], { BACKUP_PASSPHRASE: PASS }, store, now)
    expect(readdirSync(dir).sort()).toEqual(['README.md', 'talent-2026-06-01.bin', 'talent-2026-12-15.bin'])
    expect(report).toMatch(/removed 1/)
    const file = readFileSync(join(dir, 'talent-2026-12-15.bin'))
    expect(file.includes(Buffer.from('ana@club.es'))).toBe(false)
    expect(Object.keys(JSON.parse(decryptBackup(file, PASS))).sort()).toEqual(['clubs', 'invitations', 'link_proposals', 'memberships', 'persons'])
  }, 30_000)

  it('«backup» without a passphrase writes nothing and fails; so does an unknown command', async () => {
    const store = await populated()
    const dir = folder()
    await expect(runOps(['backup', dir], {}, store)).rejects.toThrow(/BACKUP_PASSPHRASE/)
    expect(readdirSync(dir)).toEqual([])
    await expect(runOps(['nothing', dir], {}, store)).rejects.toThrow(/unknown command/i)
  }, 30_000)
})
