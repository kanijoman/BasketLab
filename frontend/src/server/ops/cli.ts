// Entry point of the scheduled action: ``npx tsx src/server/ops/cli.ts <links|clubs|backup> <path>``. The database is ``DATABASE_URL_READONLY`` (a role that can only SELECT: if the secret leaks nothing can be written);
// it never migrates. Ordinary Postgres here (the runner is not a function of Vercel).
import pg from 'pg'
import { sqlFromPool, type PoolLike } from '../talent/production'
import { TalentStore } from '../store/talentStore'
import { runOps } from './run'

const url = process.env.DATABASE_URL_READONLY
if (!url) {
  console.error('DATABASE_URL_READONLY is not set')
  process.exit(2)
}
const pool = new pg.Pool({ connectionString: url, max: 2 })
try {
  console.log(await runOps(process.argv.slice(2), process.env, new TalentStore(sqlFromPool(pool as unknown as PoolLike))))
} catch (error) {
  console.error(error instanceof Error ? error.message : error)
  process.exitCode = 1
} finally {
  await pool.end()
}
