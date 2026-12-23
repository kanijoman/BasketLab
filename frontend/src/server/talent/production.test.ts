// @vitest-environment node
import { describe, expect, it } from 'vitest'
import { configFromEnv, sqlFromPool } from './production'

const ENV = { GOOGLE_CLIENT_ID: 'id', GOOGLE_CLIENT_SECRET: 'secret', SESSION_SECRET: 'a-secret-of-at-least-32-characters-long!!', DATABASE_URL: 'postgres://x', TALENT_ADMIN_EMAILS: 'Owner@basketlab.es, other@x.es ,' }

describe('the production wiring (#987)', () => {
  it('with everything set it gives the config, with the admin emails split and trimmed', () => {
    expect(configFromEnv(ENV)).toEqual({ clientId: 'id', clientSecret: 'secret', sessionSecret: ENV.SESSION_SECRET, adminEmails: ['Owner@basketlab.es', 'other@x.es'], publicOrigin: undefined })
    expect(configFromEnv({ ...ENV, TALENT_PUBLIC_ORIGIN: 'https://talent.example/' })?.publicOrigin).toBe('https://talent.example')
  })

  it.each(['GOOGLE_CLIENT_ID', 'GOOGLE_CLIENT_SECRET', 'SESSION_SECRET', 'DATABASE_URL'])('without %s there is no config: the routes stay inert', name => {
    expect(configFromEnv({ ...ENV, [name]: '' })).toBeNull()
    expect(configFromEnv({ ...ENV, [name]: undefined })).toBeNull()
  })

  it('the master key of Talent is optional (#1375): without it, or with one that is too short, there is a config that gives no key; the blanks of a copy and paste are not part of it', () => {
    const master = 'the-master-key-of-talent-43-characters-long'
    expect(configFromEnv({ ...ENV, TALENT_MASTER_KEY: ` ${master}\n` })?.masterKey).toBe(master)
    for (const value of [undefined, '', 'short']) expect(configFromEnv({ ...ENV, TALENT_MASTER_KEY: value })).toMatchObject({ clientId: 'id', masterKey: undefined })
  })

  it('a short session secret leaves the routes inert too (a weak key would sign anything)', () => {
    expect(configFromEnv({ ...ENV, SESSION_SECRET: 'short' })).toBeNull()
  })
})

function fakePool() {
  const log: string[] = []
  const client = { query: async (text: string) => { log.push(text); return { rows: [] } }, release: () => { log.push('release') } }
  return { log, pool: { query: async (text: string) => { log.push(`pool:${text}`); return { rows: [{ a: 1 }] } }, connect: async () => client } }
}

describe('the Postgres of Neon behind the Sql interface (#987)', () => {
  it('a plain query goes through the pool', async () => {
    const { pool, log } = fakePool()
    expect((await sqlFromPool(pool).query('SELECT 1')).rows).toEqual([{ a: 1 }])
    expect(log).toEqual(['pool:SELECT 1'])
  })

  it('a transaction runs on ONE connection, commits when it ends and always gives the connection back', async () => {
    const { pool, log } = fakePool()
    expect(await sqlFromPool(pool).transaction(async tx => { await tx.query('A'); return 7 })).toBe(7)
    expect(log).toEqual(['BEGIN', 'A', 'COMMIT', 'release'])
  })

  it('an error rolls back, is thrown again, and the connection is still given back', async () => {
    const { pool, log } = fakePool()
    await expect(sqlFromPool(pool).transaction(async tx => { await tx.query('A'); throw new Error('boom') })).rejects.toThrow('boom')
    expect(log).toEqual(['BEGIN', 'A', 'ROLLBACK', 'release'])
  })
})
