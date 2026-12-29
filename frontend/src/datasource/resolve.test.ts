import { describe, expect, it } from 'vitest'
import { ScopedAccessError } from '@live-package/crypto'
import { DataNotAvailable, DataUnavailable, fromSource, isNotPublished } from './resolve'
import { WebDataNotPublished, WebDataUnavailable } from '@/webdata/client'

// The ONE policy (issues #329, #334, #1199): a dataset reads the published files and NOTHING asks a server in its place (the API was retired): if they cannot answer, the reader gets
// a clear error (or the neutral value the caller says). An access problem is not «cannot answer» either (the reader must unlock); any other error is an error.
describe('fromSource', () => {
  it('the local answer is used', async () => {
    expect(await fromSource('team-stats', async () => 'local')).toBe('local')
  })

  it('nothing answers (null): a clear error that names the dataset', async () => {
    const error = await fromSource('team-stats', async () => null).catch(e => e)
    expect(error).toBeInstanceOf(DataNotAvailable)
    expect((error as DataNotAvailable).dataset).toBe('team-stats')
    expect((error as Error).message).toMatch(/no están disponibles todavía/i)
    expect((error as Error).message).not.toMatch(/servidor/i)                                 // there is none (#1199): the reader cannot do anything with that
  })

  it.each([
    ['DataUnavailable', () => new DataUnavailable('Datos no disponibles.')],
    ['WebDataUnavailable (the publication cannot be read)', () => new WebDataUnavailable('No se pudo conectar con los datos publicados.')],
    ['WebDataNotPublished (the publication does not have it)', () => new WebDataNotPublished('Esta competición no tiene los tiros publicados.')],
  ])('the published files fail (%s): that error, which already says why, reaches the caller', async (_name, make) => {
    const failure = make()
    await expect(fromSource('team-stats', async () => { throw failure })).rejects.toBe(failure)
  })

  it('the files do not have it and the caller has a neutral value: that value (not an error), for null and for what is not published', async () => {
    expect(await fromSource<string[]>('scouting', async () => null, () => [])).toEqual([])
    expect(await fromSource<string[]>('scouting', async () => { throw new WebDataNotPublished('no') }, () => [])).toEqual([])
  })

  // #1432: without a connection the scouting of a rival said «this competition has no scouting published»
  it('the files cannot be read: the failure reaches the caller even when it has a neutral value («nothing published» would be false)', async () => {
    const failure = new WebDataUnavailable('No se pudo conectar con los datos publicados.')
    await expect(fromSource<string[]>('scouting', async () => { throw failure }, () => [])).rejects.toBe(failure)
  })

  it('the reader has no key: the access error reaches the caller, not the neutral value', async () => {
    await expect(fromSource('team-report', async () => { throw new ScopedAccessError('sin acceso') }, () => 'neutral')).rejects.toBeInstanceOf(ScopedAccessError)
  })

  it('the local side fails for another reason: that error is not hidden', async () => {
    await expect(fromSource('team-stats', async () => { throw new TypeError('bug') }, () => 'neutral')).rejects.toBeInstanceOf(TypeError)
  })
})

// #1432: only what was read and is not there is «not published»; everything else is a failure the reader has to know of, and may try again.
it.each([
  ['a question the files cannot answer', new DataNotAvailable('team-stats'), true],
  ['a section the publication does not have', new WebDataNotPublished('no'), true],
  ['a publication that cannot be read', new WebDataUnavailable('down'), false],
  ['no key', new ScopedAccessError('sin acceso'), false],
  ['any other error', new TypeError('bug'), false],
  ['nothing', undefined, false],
])('isNotPublished: %s', (_name, error, expected) => {
  expect(isNotPublished(error)).toBe(expected)
})
