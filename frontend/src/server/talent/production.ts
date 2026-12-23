// The production wiring of the Talent routes (#987): the configuration comes from the environment of the Vercel project and, without ALL of it, there is none (the routes answer 404). The database is
// Neon (a Postgres pool over WebSockets, which supports transactions) behind the ``Sql`` interface of the store; the tests use PGlite for the same SQL.
import { Pool } from '@neondatabase/serverless'
import { TalentStore } from '../store/talentStore.js'
import type { Sql } from '../store/sql.js'
import type { TalentConfig, TalentDeps } from './routes.js'

type Env = Record<string, string | undefined>
const MIN_SECRET = 32
const atLeast = (value: string | undefined) => (value && value.length >= MIN_SECRET ? value : undefined)

export function configFromEnv(env: Env): TalentConfig | null {
  const [clientId, clientSecret, sessionSecret, databaseUrl] = [env.GOOGLE_CLIENT_ID, env.GOOGLE_CLIENT_SECRET, env.SESSION_SECRET, env.DATABASE_URL]
  if (!clientId || !clientSecret || !sessionSecret || sessionSecret.length < MIN_SECRET || !databaseUrl) return null
  const origin = env.TALENT_PUBLIC_ORIGIN?.trim().replace(/\/+$/, '')
  return { clientId, clientSecret, sessionSecret, adminEmails: (env.TALENT_ADMIN_EMAILS ?? '').split(',').map(e => e.trim()).filter(Boolean), publicOrigin: origin || undefined, masterKey: atLeast(env.TALENT_MASTER_KEY?.trim()) }
}

interface ClientLike { query(text: string, params?: unknown[]): Promise<{ rows: unknown[] }>; release(): void }
export interface PoolLike { query(text: string, params?: unknown[]): Promise<{ rows: unknown[] }>; connect(): Promise<ClientLike> }

export function sqlFromPool(pool: PoolLike): Sql {
  const over = (run: (text: string, params: unknown[]) => Promise<{ rows: unknown[] }>): Omit<Sql, 'transaction'> => ({
    query: (async (text: string, params: unknown[] = []) => ({ rows: (await run(text, params)).rows })) as Sql['query'],
  })
  return {
    ...over((text, params) => pool.query(text, params)),
    transaction: async fn => {
      const client = await pool.connect()
      try {
        await client.query('BEGIN')
        const out = await fn({ ...over((text, params) => client.query(text, params)), transaction: () => Promise.reject(new Error('nested transaction')) })
        await client.query('COMMIT')
        return out
      } catch (error) {
        await client.query('ROLLBACK').catch(() => undefined)
        throw error
      } finally {
        client.release()
      }
    },
  }
}

let cached: { deps: TalentDeps; ready: Promise<void> } | null | undefined

/** The deps of this deployment, built once per instance, or ``null`` when it is not configured. ``ready`` is the migration of the schema (idempotent, once per instance); if it fails (the database of the free plan of
 * Neon sleeps and may not wake up in time) the next request starts again, or the instance would answer 500 for as long as it lives (#1397). */
export function productionDeps(env: Env = process.env): { deps: TalentDeps; ready: Promise<void> } | null {
  if (cached !== undefined) return cached
  const config = configFromEnv(env)
  if (!config) return (cached = null)
  const pool = new Pool({ connectionString: env.DATABASE_URL })
  pool.on('error', (error: Error) => console.error('Neon closed an idle connection:', error.message))      // with nobody listening, it would end the process
  const store = new TalentStore(sqlFromPool(pool as unknown as PoolLike))
  const ready = store.migrate()
  ready.catch(() => { cached = undefined })
  return (cached = { deps: { config, store, now: () => Math.floor(Date.now() / 1000), fetch }, ready })
}
