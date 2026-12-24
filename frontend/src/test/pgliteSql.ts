// A real Postgres in memory (PGlite) behind the ``Sql`` interface of the store (#986): the tests of the store run the SQL that production runs on Neon, not a fake.
import { PGlite } from '@electric-sql/pglite'
import type { Sql } from '../server/store/sql'

const wrap = (db: Pick<PGlite, 'query'>): Omit<Sql, 'transaction'> => ({
  query: async <T,>(text: string, params: unknown[] = []) => ({ rows: (await db.query<T>(text, params)).rows }),
})

/** The files of a database nobody has written in, once per test file: starting from nothing takes four times as long as from them, and in a busy CI a test that needs three ran out of its 5 s (#1411). */
let empty: Promise<Blob> | undefined

async function dumpEmpty(): Promise<Blob> {
  const db = new PGlite()
  await db.waitReady                                  // a dump asked for before never ends
  const files = await db.dumpDataDir('none')
  await db.close()
  return files
}

export async function memorySql(): Promise<Sql> {
  empty ??= dumpEmpty()
  const db = new PGlite({ loadDataDir: await empty })
  await db.waitReady
  return { ...wrap(db), transaction: fn => db.transaction(tx => fn({ ...wrap(tx), transaction: () => Promise.reject(new Error('nested transaction')) })) }
}
