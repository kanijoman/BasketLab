// The cold backup of the staff database (#1367, decision 3 of #895): the whole database as JSON (``TalentStore.exportAll``) ENCRYPTED before it leaves the runner (it holds emails and Google ``sub``s, personal
// data), named by its day and kept 30 days plus the first copy of each of the last 12 months. A person deleted (RGPD) disappears from the database at once and from the copies when these expire: at most 12 months.
import { createCipheriv, createDecipheriv, randomBytes, scryptSync } from 'node:crypto'
import type { TalentStore } from '../store/talentStore'

const MAGIC = Buffer.from('BLBK1')
const [SALT, IV, TAG] = [16, 12, 16]
export const MIN_PASSPHRASE = 16

function keyOf(passphrase: string, salt: Buffer): Buffer {
  return scryptSync(passphrase, salt, 32)
}

/** AES-256-GCM with a key derived (scrypt) from the passphrase: ``BLBK1 | salt | iv | tag | ciphertext``. A new salt and iv every time, so two copies of the same text are different bytes. */
export function encryptBackup(text: string, passphrase: string): Buffer {
  if (passphrase.length < MIN_PASSPHRASE) throw new Error(`the passphrase must have at least ${MIN_PASSPHRASE} characters`)
  const [salt, iv] = [randomBytes(SALT), randomBytes(IV)]
  const cipher = createCipheriv('aes-256-gcm', keyOf(passphrase, salt), iv)
  const body = Buffer.concat([cipher.update(text, 'utf-8'), cipher.final()])
  return Buffer.concat([MAGIC, salt, iv, cipher.getAuthTag(), body])
}

/** The text of a copy; a wrong passphrase, a damaged or truncated file, or a file that is not a copy throws (GCM authenticates: never damaged data). */
export function decryptBackup(file: Buffer, passphrase: string): string {
  const header = MAGIC.length + SALT + IV + TAG
  if (file.length < header || !file.subarray(0, MAGIC.length).equals(MAGIC)) throw new Error('not a backup of the staff database')
  const salt = file.subarray(MAGIC.length, MAGIC.length + SALT)
  const iv = file.subarray(MAGIC.length + SALT, MAGIC.length + SALT + IV)
  const tag = file.subarray(MAGIC.length + SALT + IV, header)
  const decipher = createDecipheriv('aes-256-gcm', keyOf(passphrase, salt), iv)
  decipher.setAuthTag(tag)
  return Buffer.concat([decipher.update(file.subarray(header)), decipher.final()]).toString('utf-8')
}

/** Restore a copy into an EMPTY database (it never merges). */
export function restoreAll(store: TalentStore, dump: Record<string, Array<Record<string, unknown>>>): Promise<void> {
  return store.restore(dump)
}

const NAME = /^talent-(\d{4})-(\d{2})-(\d{2})\.bin$/
const DAY_MS = 86_400_000
export const DAILY = 30
export const MONTHS = 12

export const backupName = (date: Date): string => `talent-${date.toISOString().slice(0, 10)}.bin`

/** What to keep: the last 30 days (today included) and the first copy of each of the last 12 months. Names that are not copies are in neither list (never touched). */
export function pruneBackups(names: string[], now: Date): { keep: string[]; remove: string[] } {
  const today = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate())
  const todayMonth = now.getUTCFullYear() * 12 + now.getUTCMonth()
  const copies = names.filter(n => NAME.test(n)).sort()
  const firstOfMonth = new Set<string>()
  const seen = new Set<number>()
  for (const name of copies) {                                                    // sorted: the first one seen of a month is its earliest
    const [, y, m] = NAME.exec(name)!
    const month = Number(y) * 12 + Number(m) - 1
    if (!seen.has(month)) { seen.add(month); if (todayMonth - month < MONTHS) firstOfMonth.add(name) }
  }
  const keep: string[] = []
  const remove: string[] = []
  for (const name of copies) {
    const [, y, m, d] = NAME.exec(name)!
    const age = Math.round((today - Date.UTC(Number(y), Number(m) - 1, Number(d))) / DAY_MS)
    ;(age < DAILY || firstOfMonth.has(name) ? keep : remove).push(name)
  }
  return { keep, remove }
}
