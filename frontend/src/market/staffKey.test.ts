import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { loadCompetitionRows, loadPersonCompetitions, loadTalentCompetitions, rehearseClosing, resetTalentData, setTalentBase, whyNoAccess } from './data'
import { forgetStaffKey, StaffAccessError } from './staffKey'
import { closedManifest, FBCYL_KEY, keyOf, LF2_KEY, readTalent, refusal, resealedManifest, serveStaffKey, serveTalentData, TALENT_BASE, VECTOR_CLUB, VECTOR_SECRET } from '@/test/talentDataHost'
import type { WebDataHost } from '@/test/webDataHost'

/** Reading Talent with the key of a club (#1375), against the REAL publication of the exporter without its open key: the server gives the key and the grant of the manifest has the one of the files. */
let host: WebDataHost
beforeEach(() => { localStorage.clear(); resetTalentData(); forgetStaffKey(); setTalentBase(TALENT_BASE); host = serveTalentData() })
const close = () => { host.override['index.json'] = closedManifest() }
const downloads = () => host.requested.filter(f => f !== 'index.json')

describe('while the open key is published', () => {
  it('nobody is asked for anything: the data opens as always and the server is not called', async () => {
    const asked = serveStaffKey(refusal(401))
    expect((await loadCompetitionRows(LF2_KEY)).rows.length).toBeGreaterThan(0)
    expect(await whyNoAccess()).toBeNull()
    expect(asked).not.toHaveBeenCalled()
  })
})

describe('when it is not', () => {
  it.each([`club:${VECTOR_CLUB}`, 'proyecto'])('%s opens everything with its key, which is asked once however many files are opened', async scope => {
    close()
    const asked = serveStaffKey(() => keyOf(scope))
    const [feb, fbcyl, competitions] = await Promise.all([loadCompetitionRows(LF2_KEY), loadCompetitionRows(FBCYL_KEY), loadPersonCompetitions('feb:10100')])
    expect([feb.rows.length > 0, fbcyl.rows.length > 0, competitions]).toEqual([true, true, [LF2_KEY]])
    expect(await whyNoAccess()).toBeNull()
    expect(asked).toHaveBeenCalledTimes(1)
  })

  it.each([
    ['there is no session', refusal(401), 'login'],
    ['the person has no club', refusal(403), 'no-club'],
    ['the club is not in the publication yet', () => keyOf('club:new'), 'not-published'],
    ['the server has no key to give', refusal(404), 'unavailable'],
    ['the server fails', refusal(500), 'unavailable'],
    ['the host answers the page of the app', () => new Response('<!doctype html>', { headers: { 'content-type': 'text/html' } }), 'unavailable'],
    ['the network fails', () => Promise.reject(new Error('offline')), 'unavailable'],
    ['the key of the server is not the one of the publication', () => keyOf(`club:${VECTOR_CLUB}`, 'a-master-key-that-is-not-the-one-of-the-data'), 'unavailable'],
  ] as const)('and %s, it says why and no file is downloaded: nobody could open it', async (_name, answer, reason) => {
    close()
    serveStaffKey(answer)
    expect(await whyNoAccess()).toBe(reason)
    const failure = await loadCompetitionRows(LF2_KEY).catch((e: unknown) => e)
    expect(failure).toBeInstanceOf(StaffAccessError)
    expect((failure as StaffAccessError).reason).toBe(reason)
    expect(downloads()).toEqual([])
    expect((await loadTalentCompetitions()).length).toBeGreaterThan(0)                 // what the manifest says is no secret
  })

  it('a failure is not remembered: the next time the server is asked again', async () => {
    close()
    let up = false
    serveStaffKey(() => (up ? keyOf() : refusal(500)()))
    expect(await whyNoAccess()).toBe('unavailable')
    up = true
    expect(await whyNoAccess()).toBeNull()
    expect((await loadCompetitionRows(LF2_KEY)).rows.length).toBeGreaterThan(0)
  })

  it('neither is a key that does not open the publication: once the server has the right one, it is asked for it', async () => {
    close()
    let master = 'a-master-key-that-is-not-the-one-of-the-data'
    const asked = serveStaffKey(() => keyOf(undefined, master))
    expect(await whyNoAccess()).toBe('unavailable')
    master = VECTOR_SECRET
    expect(await whyNoAccess()).toBeNull()
    expect(asked).toHaveBeenCalledTimes(2)
  })

  it('a publication replaced while a file waits for its key is read with the keys of the new one, not with those of the one before', async () => {
    close()
    let give!: (key: Promise<Response>) => void
    const asked = serveStaffKey(() => new Promise<Response>(resolve => { give = resolve }))
    const reading = loadCompetitionRows(LF2_KEY)
    await vi.waitFor(() => expect(asked).toHaveBeenCalled())
    host.override['index.json'] = await resealedManifest()
    resetTalentData()                                                                   // what another read does when its file has gone
    give(keyOf())
    expect((await reading).rows.length).toBeGreaterThan(0)
  })

  it('the key is kept nowhere in the browser', async () => {
    close()
    serveStaffKey(() => keyOf())
    await loadCompetitionRows(LF2_KEY)
    expect([localStorage.length, sessionStorage.length, document.cookie]).toEqual([0, 0, ''])
  })

  it('a publication that is closed while the page is open asks for the key when a file it knew has gone', async () => {
    const lf2 = (await loadTalentCompetitions()).find(c => c.key === LF2_KEY)!
    const manifest = JSON.parse(closedManifest()) as { competitions: Array<{ key: string; file: string }> }
    manifest.competitions.find(c => c.key === LF2_KEY)!.file = 'players/sealed-again.json'
    host.override = { 'index.json': JSON.stringify(manifest), [lf2.file]: null, 'players/sealed-again.json': readTalent(lf2.file) }
    const asked = serveStaffKey(() => keyOf())
    expect((await loadCompetitionRows(LF2_KEY)).rows.length).toBeGreaterThan(0)
    expect(asked).toHaveBeenCalledTimes(1)
  })
})

describe('the rehearsal of the closing (#1376): the publication is open and this visit reads it as if it were not', () => {
  afterEach(() => rehearseClosing(false))

  it('who has no session does not read it, and a member of a club does with their key alone', async () => {
    rehearseClosing()
    serveStaffKey(refusal(401))
    expect(await whyNoAccess()).toBe('login')
    await expect(loadCompetitionRows(LF2_KEY)).rejects.toBeInstanceOf(StaffAccessError)
    expect(downloads()).toEqual([])
    const asked = serveStaffKey(() => keyOf())
    expect((await loadCompetitionRows(LF2_KEY)).rows.length).toBeGreaterThan(0)
    expect(asked).toHaveBeenCalledTimes(1)
  })

  it('finds out a server whose master key is not the one of the publication, before anybody is left out', async () => {
    rehearseClosing()
    serveStaffKey(() => keyOf(`club:${VECTOR_CLUB}`, 'a-master-key-that-is-not-the-one-of-the-data'))
    expect(await whyNoAccess()).toBe('unavailable')
  })
})
