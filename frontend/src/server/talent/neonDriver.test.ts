// @vitest-environment node
/** The store through the driver of Neon (#1397), which only production used: its WebSocket ends here in a Postgres in memory (PGlite), which speaks the same protocol. What the driver answers is not what PGlite does on its
 *  own (a ``bigint`` comes as a text), and the pool, the transactions and the connections that Neon closes are its own. */
import { PGlite } from '@electric-sql/pglite'
import { neonConfig, Pool } from '@neondatabase/serverless'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { TalentStore } from '../store/talentStore'
import { sqlFromPool, type PoolLike } from './production'

const NOW = 1_800_000_000
const who = (email: string) => ({ sub: `g-${email}`, email, name: 'Ana', emailAuthoritative: true })
let sockets: PgliteSocket[] = []
let db: PGlite
let pool: Pool

class PgliteSocket extends EventTarget {
  readyState = 0
  binaryType = 'arraybuffer'
  private sent = Promise.resolve()
  constructor() {
    super()
    sockets.push(this)
    setTimeout(() => { this.readyState = 1; this.dispatchEvent(new Event('open')) })
  }
  send(data: ArrayBuffer | Uint8Array) {
    const bytes = data instanceof Uint8Array ? data.slice() : new Uint8Array(data)
    this.sent = this.sent.then(async () => {
      const answer = await db.execProtocolRaw(bytes)
      if (answer.length && this.readyState === 1) this.dispatchEvent(new MessageEvent('message', { data: answer.slice().buffer }))
    })
  }
  close() {
    if (this.readyState < 3) { this.readyState = 3; this.dispatchEvent(new Event('close')) }
  }
}

beforeEach(async () => {
  db = await PGlite.create()
  sockets = []
  neonConfig.webSocketConstructor = PgliteSocket as unknown as typeof WebSocket
  neonConfig.pipelineConnect = false                                          // PGlite asks for no password
  pool = new Pool({ connectionString: 'postgres://user:password@db.example/talent' })
})
afterEach(async () => { await pool.end(); await db.close() })

it('an invitation is made, spent once in its transaction and copied; the counter counts', async () => {
  const store = new TalentStore(sqlFromPool(pool as unknown as PoolLike))
  await store.migrate()
  await store.migrate()                                                       // every instance does it
  const club = await store.createClub('Club Ñ', NOW)
  await store.invite(club.id, 'ana@gmail.com', 'admin', NOW)
  expect(await store.joinWithInvitation(who('ana@gmail.com'), NOW + 60)).toEqual({ ok: true, clubId: club.id, role: 'admin' })
  expect(await store.joinWithInvitation(who('ana@gmail.com'), NOW + 60)).toEqual({ ok: false, reason: 'none' })
  await store.invite(club.id, 'bea@gmail.com', 'lector', NOW)
  expect(await store.joinWithInvitation(who('bea@gmail.com'), NOW + 8 * 86_400)).toEqual({ ok: false, reason: 'expired' })
  expect((await store.findPerson('g-ana@gmail.com'))?.membership).toEqual({ clubId: club.id, role: 'admin' })
  expect([await store.hit('login:x', NOW, NOW), await store.hit('login:x', NOW, NOW)]).toEqual([1, 2])
  expect((await store.exportAll()).invitations).toHaveLength(2)
})

it('a connection that Neon closes while nobody uses it is opened again by the next query', async () => {
  const closed = vi.fn()
  pool.on('error', closed)
  const store = new TalentStore(sqlFromPool(pool as unknown as PoolLike))
  await store.migrate()
  for (const socket of sockets) socket.close()
  await vi.waitFor(() => expect(closed).toHaveBeenCalled())
  expect(await store.listClubs()).toEqual([])
  expect(sockets).toHaveLength(2)
})
