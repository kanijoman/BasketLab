// @vitest-environment node
import { describe, expect, it } from 'vitest'
import { decryptScoped, fromBase64, unwrapKey, type Wrap } from '@live-package/crypto'
import { readTalent, VECTOR_CLUB, VECTOR_SECRET } from '../../test/talentDataHost'
import { readerScope, scopeKey } from './readerKey'

/** The key of a reader (#1375) is the one the publication (`src/market/access.py`, Python) wrapped their grant with: checked against the REAL publication of the vectors, sealed by the exporter. */
const manifest = JSON.parse(readTalent('index.json')) as { scope: string; grants: Wrap[]; competitions: Array<{ file: string; wraps: Wrap[]; players: number }> }

describe('the key of a reader (#1375)', () => {
  it.each(['proyecto', `club:${VECTOR_CLUB}`])('of %s opens its grant, and what it has opens the files', async scope => {
    const grant = manifest.grants.find(g => g.scope === scope)!
    const key = await unwrapKey(grant, fromBase64(await scopeKey(VECTOR_SECRET, scope)))
    const entry = manifest.competitions[0]
    const document = JSON.parse(await decryptScoped(readTalent(entry.file), entry.wraps, [{ scope: manifest.scope, key: key! }])) as { rows: unknown[] }
    expect(document.rows).toHaveLength(entry.players)
  })

  it('of another club, or made with another master, opens nothing', async () => {
    const grant = manifest.grants.find(g => g.scope === `club:${VECTOR_CLUB}`)!
    expect(await unwrapKey(grant, fromBase64(await scopeKey(VECTOR_SECRET, 'club:another')))).toBeNull()
    expect(await unwrapKey(grant, fromBase64(await scopeKey(`${VECTOR_SECRET}.`, `club:${VECTOR_CLUB}`)))).toBeNull()
  })

  it('is of the club of the person; the administrator of the project reads as the project, with a club or without one', () => {
    expect(readerScope({ clubId: 'a', projectAdmin: false })).toBe('club:a')
    expect(readerScope({ clubId: null, projectAdmin: true })).toBe('proyecto')
    expect(readerScope({ clubId: 'a', projectAdmin: true })).toBe('proyecto')
    expect(readerScope({ clubId: null, projectAdmin: false })).toBeNull()
  })
})
