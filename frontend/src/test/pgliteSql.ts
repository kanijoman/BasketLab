// A real Postgres in memory (PGlite) behind the ``Sql`` interface of the store (#986): the tests of the store run the SQL that production runs on Neon, not a fake.
import { PGlite } from '@electric-sql/pglite'
import type { Sql } from '../server/store/sql'

const wrap = (db: Pick<PGlite, 'query'>): Omit<Sql, 'transaction'> => ({
  query: async <T,>(text: string, params: unknown[] = []) => ({ rows: (await db.query<T>(text, params)).rows }),
})

export async function memorySql(): Promise<Sql> {
  const db = new PGlite()
  await db.waitReady
  return { ...wrap(db), transaction: fn => db.transaction(tx => fn({ ...wrap(tx), transaction: () => Promise.reject(new Error('nested transaction')) })) }
}
