import { describe, expect, it } from 'vitest'
import { freshnessNotice, freshnessNotices, STALE_AFTER_HOURS } from './sourceFreshness'
import type { SourceFreshness } from '@/webdata/client'

// The notice of a stale external source (#884, PR C): discreet, with the date of the data, and only when there is something to say: the last run of the source failed, or its last good data is more than a day and
// a half old. A source that is fine says nothing; a competition of FEB or FBCYL never has one; a source the publication does not mention is not a reason to alarm anybody.
const NOW = Date.parse('2026-11-18T12:00:00Z')
const entry = (over: Partial<SourceFreshness>): SourceFreshness => ({ source: 'ncaa', state: 'ok', ok: true, last_ok: '2026-11-18T07:00:00Z', finished: '2026-11-18T07:00:00Z', games: 13, unreliable: 0, published: 13, ...over })
const NCAA = 'NCAA_D1_2026_SEC'

describe('the notice of a source that is not fresh', () => {
  it('says nothing when the last run worked and is recent', () => {
    expect(freshnessNotice(NCAA, [entry({})], NOW)).toBeNull()
  })

  it('says the data is from the day it last worked when the last run failed', () => {
    expect(freshnessNotice(NCAA, [entry({ state: 'failed', ok: false, last_ok: '2026-11-17T07:00:00Z', finished: '2026-11-18T07:00:00Z' })], NOW)).toBe('Datos de NCAA del 17/11: la última actualización falló.')
  })

  it('says it too when the source never worked', () => {
    expect(freshnessNotice(NCAA, [entry({ state: 'failed', ok: false, last_ok: undefined })], NOW)).toBe('La última actualización de NCAA falló.')
  })

  it('says the date when the last good data is old even if nothing failed (the schedule did not run)', () => {
    expect(freshnessNotice(NCAA, [entry({ last_ok: '2026-11-15T07:00:00Z' })], NOW)).toBe('Datos de NCAA del 15/11.')
  })

  it('has a limit of a day and a half: below it nothing, above it the date', () => {
    const hoursAgo = (h: number) => new Date(NOW - h * 3600_000).toISOString().replace(/\.\d+Z$/, 'Z')
    expect(STALE_AFTER_HOURS).toBe(36)
    expect(freshnessNotice(NCAA, [entry({ last_ok: hoursAgo(35.9) })], NOW)).toBeNull()
    expect(freshnessNotice(NCAA, [entry({ last_ok: hoursAgo(36.1) })], NOW)).toMatch(/^Datos de NCAA del \d\d\/\d\d\.$/)
  })

  it.each(['', 'L_F_-2_2025_2026_Liga_Regular_B', 'FBCYL_1ª_FASE-GRUPO_A-1_2026_', 'NCAAB_2026'])('says nothing of %s when the publication tells nothing of its source (#1147)', collection => {
    expect(freshnessNotice(collection, [entry({ state: 'failed', ok: false })], NOW)).toBeNull()        // the list only has NCAA: a FEB or FBCYL competition is no external one
  })

  it('has one for a competition of FEB and one for FBCYL, from the refresh of the archive (#1147)', () => {
    const feb = entry({ source: 'feb', state: 'failed', ok: false, last_ok: '2026-12-02T21:39:30Z', finished: '2026-12-03T13:41:10Z', games: undefined, unreliable: undefined, published: undefined })
    expect(freshnessNotice('L_F_-2_2025_2026_Liga_Regular_B', [feb], NOW)).toBe('Datos de FEB del 02/12: la última actualización falló.')
    expect(freshnessNotice('FBCYL_1ª_FASE-GRUPO_A-1_2026_', [feb], NOW)).toBeNull()                       // each competition looks at its own source
    expect(freshnessNotice('FBCYL_1ª_FASE-GRUPO_A-1_2026_', [{ ...feb, source: 'fbcyl' }], NOW)).toBe('Datos de FBCYL del 02/12: la última actualización falló.')
  })

  it('says the date of the data of FEB when its refresh did not run for more than a day and a half', () => {
    expect(freshnessNotice('LF2_2025_A', [entry({ source: 'feb', last_ok: '2026-11-15T07:00:00Z' })], NOW)).toBe('Datos de FEB del 15/11.')
    expect(freshnessNotice('LF2_2025_A', [entry({ source: 'feb' })], NOW)).toBeNull()
  })

  it('looks at the source of the competition and not at the others', () => {
    const list = [entry({ source: 'fiba', state: 'failed', ok: false }), entry({ source: 'ncaa' })]
    expect(freshnessNotice(NCAA, list, NOW)).toBeNull()
    expect(freshnessNotice('FIBA_U18_EuroBasket_2026_', list, NOW)).toMatch(/FIBA/)
  })

  it('says nothing about a source the publication does not mention, or with no list at all', () => {
    expect(freshnessNotice(NCAA, [entry({ source: 'acb', state: 'failed', ok: false })], NOW)).toBeNull()
    expect(freshnessNotice(NCAA, [], NOW)).toBeNull()
  })

  it('writes the day by its UTC date, so the text does not depend on the time zone of the browser', () => {
    expect(freshnessNotice(NCAA, [entry({ state: 'failed', ok: false, last_ok: '2026-11-17T23:30:00Z' })], NOW)).toContain('17/11')
  })
})

// #1251: Talent has no competition in the address: it says how fresh the archive it publishes from is, once, with the sources that are in the same state together («FEB y FBCYL»).
describe('the notices of Talent', () => {
  const feb = (over: Partial<SourceFreshness> = {}) => entry({ source: 'feb', games: undefined, unreliable: undefined, published: undefined, ...over })
  const fbcyl = (over: Partial<SourceFreshness> = {}) => feb({ source: 'fbcyl', ...over })

  it('says nothing when the archive is fresh, or when the publication says nothing of it', () => {
    expect(freshnessNotices([feb(), fbcyl()], NOW)).toEqual([])
    expect(freshnessNotices([], NOW)).toEqual([])
  })

  it('says it once for the sources that are in the same state: «FEB y FBCYL»', () => {
    const failed = { state: 'failed', ok: false, last_ok: '2026-11-17T07:00:00Z' }
    expect(freshnessNotices([feb(failed), fbcyl(failed)], NOW)).toEqual(['Datos de FEB y FBCYL del 17/11: la última actualización falló.'])
  })

  it('says it apart for the sources that are not', () => {
    expect(freshnessNotices([feb({ state: 'failed', ok: false, last_ok: '2026-11-17T07:00:00Z' }), fbcyl({ last_ok: '2026-11-15T07:00:00Z' })], NOW))
      .toEqual(['Datos de FEB del 17/11: la última actualización falló.', 'Datos de FBCYL del 15/11.'])
  })

  it('says the date when the last good data is more than a day and a half old, and that it never worked when it did not', () => {
    expect(freshnessNotices([feb({ last_ok: '2026-11-15T07:00:00Z' }), fbcyl({ last_ok: '2026-11-15T07:00:00Z' })], NOW)).toEqual(['Datos de FEB y FBCYL del 15/11.'])
    expect(freshnessNotices([feb({ state: 'failed', ok: false, last_ok: undefined }), fbcyl({ state: 'failed', ok: false, last_ok: undefined })], NOW)).toEqual(['La última actualización de FEB y FBCYL falló.'])
  })

  it('does not speak of the external sources: they have their own publication and their own notice', () => {
    expect(freshnessNotices([entry({ state: 'failed', ok: false })], NOW)).toEqual([])
  })
})
