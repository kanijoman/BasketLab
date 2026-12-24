// @vitest-environment node
// The database of the tests of the store (#1411): a clean one every time, without paying every time for a Postgres that starts from nothing.
import { expect, test, vi } from 'vitest'
import type { PGliteOptions } from '@electric-sql/pglite'
import { memorySql } from './pgliteSql'

const started = vi.hoisted(() => [] as Array<PGliteOptions | undefined>)
vi.mock('@electric-sql/pglite', async original => {
  const { PGlite } = await original<typeof import('@electric-sql/pglite')>()
  return { PGlite: class extends PGlite { constructor(options?: PGliteOptions) { super(options); started.push(options) } } }
})

const tables = async (sql: Awaited<ReturnType<typeof memorySql>>) => (await sql.query<{ tablename: string }>("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")).rows.map(row => row.tablename)

test('each database is empty whatever the ones before it wrote, and only the first one starts from nothing', async () => {
  const first = await memorySql()
  await first.query('CREATE TABLE mine (id int)')
  const second = await memorySql()
  expect(await tables(second)).toEqual([])
  await second.query('CREATE TABLE other (id int)')
  expect([await tables(first), await tables(second), await tables(await memorySql())]).toEqual([['mine'], ['other'], []])
  expect(started.filter(options => !options?.loadDataDir)).toHaveLength(1)
}, 20_000)
