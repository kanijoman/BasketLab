// The commands of the scheduled action (``.github/workflows/talent-staff-data.yml``): ``links <file>`` writes ``decisions/links.json`` (#1369), ``clubs <file>`` writes ``decisions/clubs.json`` (#1375) and
// ``backup <dir>`` writes the encrypted copy of the day, checks that it opens and prunes the old ones (#1367). They only READ the database (the action uses a read-only role); the store is injected so the tests run them over PGlite.
import { mkdirSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import type { TalentStore } from '../store/talentStore'
import { backupName, decryptBackup, encryptBackup, pruneBackups } from './backup'
import { clubsFileText } from './clubsFile'
import { linksFileText } from './linksFile'

type Env = Record<string, string | undefined>
const TABLES = ['clubs', 'invitations', 'link_proposals', 'memberships', 'persons']

async function backup(dir: string, env: Env, store: TalentStore, now: Date): Promise<string> {
  const passphrase = env.BACKUP_PASSPHRASE
  if (!passphrase) throw new Error('BACKUP_PASSPHRASE is not set: a copy is never written in the clear')
  const dump = await store.exportAll()
  const file = encryptBackup(JSON.stringify(dump), passphrase)
  const opened = JSON.parse(decryptBackup(file, passphrase)) as Record<string, unknown>      // a copy that does not open is no copy: fail now, not the day it is needed
  if (!TABLES.every(t => Array.isArray(opened[t]))) throw new Error('the copy does not have every table')
  mkdirSync(dir, { recursive: true })
  writeFileSync(join(dir, backupName(now)), file)
  const { remove } = pruneBackups(readdirSync(dir), now)
  for (const name of remove) rmSync(join(dir, name))
  return `backup ${backupName(now)}: ${TABLES.map(t => `${t} ${opened[t] instanceof Array ? opened[t].length : 0}`).join(', ')}; removed ${remove.length}`
}

export async function runOps(argv: string[], env: Env, store: TalentStore, now: Date = new Date()): Promise<string> {
  const [command, target] = argv
  if (!target) throw new Error('usage: <links|clubs|backup> <path>')
  if (command === 'links') {
    const decisions = await store.proposals.appliedDecisions()
    writeFileSync(target, linksFileText(decisions))
    return `links: ${decisions.length} decisions`
  }
  if (command === 'clubs') {
    const clubs = await store.listClubs()
    writeFileSync(target, clubsFileText(clubs.map(c => c.id)))
    return `clubs: ${clubs.length}`
  }
  if (command === 'backup') return backup(target, env, store, now)
  throw new Error(`unknown command ${command}`)
}
