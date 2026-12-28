// @vitest-environment node
import { beforeEach, describe, expect, it } from 'vitest'
import { memorySql } from '../../test/pgliteSql'
import type { LinkDecision } from './linkProposals'
import type { Sql } from './sql'
import { TalentStore } from './talentStore'

/** The decisions of the administrator of the project on two ids of FEB (#1413): one person, or two. They are kept with the ones of the other sources (`linkProposals.test.ts`), under the rules of the pipeline for ids. */
const NOW = 1_800_000_000
const owner = { sub: 'g-owner', email: 'owner@basketlab.es', name: 'Owner', emailAuthoritative: true }
const CONFLICT = { ok: false, reason: 'conflict' }

let sql: Sql
let store: TalentStore
let adminId: string
beforeEach(async () => {
  sql = await memorySql()
  store = new TalentStore(sql)
  await store.migrate()
  await store.ensureProjectAdmin(owner, [owner.email], NOW)
  adminId = (await store.findPerson(owner.sub))!.id
})

const decide = (external: string, feb: string, over: Partial<LinkDecision> = {}, at = NOW + 10) =>
  store.proposals.decide(adminId, { source: 'feb', external, feb, status: 'rejected', reason: 'revisión', ...over }, at)
/** What a decision that nobody checked would leave in the table. */
const insert = (id: string, d: Pick<LinkDecision, 'source' | 'external' | 'feb' | 'status'>) =>
  sql.query(`INSERT INTO link_proposals (id, source, external, feb, status, reason, created_sec, state) VALUES ($1, $2, $3, $4, $5, 'x', 1, 'applied')`, [id, d.source, d.external, d.feb, d.status])

describe('the decisions on two ids of FEB (#1413)', () => {
  it('are on a pair with no order: the pipeline refuses it twice however it is written, and it can be decided again once it is undone', async () => {
    const made = await decide('feb:8', 'feb:1', { aliases: ['feb:5'] })
    for (const status of ['rejected', 'linked'] as const) {
      expect(await decide('feb:8', 'feb:1', { status })).toEqual(CONFLICT)
      expect(await decide('feb:1', 'feb:8', { status })).toEqual(CONFLICT)
    }
    expect(await decide('feb:9', 'feb:1')).toMatchObject({ ok: true })                               // another id of the same person
    expect(await store.proposals.appliedDecisions()).toEqual([expect.objectContaining({ source: 'feb', external: 'feb:8', feb: 'feb:1', aliases: ['feb:5'] }), expect.objectContaining({ external: 'feb:9' })])
    await store.proposals.undo((made as { decision: { id: string } }).decision.id, adminId, NOW + 20)
    expect(await decide('feb:1', 'feb:8', {}, NOW + 30)).toMatchObject({ ok: true })
  })

  it('taken at once, one each way, leave one: the database refuses the second even if nobody checks', async () => {
    expect((await Promise.all([decide('feb:8', 'feb:1'), decide('feb:1', 'feb:8')])).map(made => made.ok).sort()).toEqual([false, true])
    await insert('a', { source: 'feb', external: 'feb:7', feb: 'feb:2', status: 'rejected' })
    await expect(insert('b', { source: 'feb', external: 'feb:2', feb: 'feb:7', status: 'rejected' })).rejects.toThrow()
    await insert('c', { source: 'feb', external: 'feb:7', feb: 'feb:3', status: 'rejected' })
  })

  it('may say that one is the same person as several others, also in a database made with the rule that did not let it (review of #1419); a player of another source is still one person', async () => {
    await sql.query(`CREATE UNIQUE INDEX IF NOT EXISTS link_proposals_applied_link ON link_proposals (source, external) WHERE state = 'applied' AND status = 'linked'`)          // as it was until then
    await store.migrate()
    for (const feb of ['feb:2', 'feb:3']) expect(await decide('feb:1', feb, { status: 'linked' })).toMatchObject({ ok: true })
    expect(await decide('feb:3', 'feb:1', { status: 'linked' })).toEqual(CONFLICT)                    // that is said already
    expect((await store.proposals.appliedDecisions()).map(d => [d.external, d.feb])).toEqual([['feb:1', 'feb:2'], ['feb:1', 'feb:3']])
    const player = { source: 'fbcyl', external: 'fbcyl:1', status: 'linked' } as const
    await insert('a', { ...player, feb: 'feb:1' })
    await expect(insert('b', { ...player, feb: 'feb:2' })).rejects.toThrow()
  })
})
