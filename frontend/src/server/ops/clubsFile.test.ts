// @vitest-environment node
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { clubsFileText } from './clubsFile'

/** `decisions/clubs.json` (#1375): the golden file is shared with `tests/test_market_access.py`, where `src/market/access.py` reads it. */
const golden = readFileSync(new URL('../../../../tests/fixtures/staff_clubs.json', import.meta.url), 'utf-8').replace(/\r\n/g, '\n')      // a checkout of Windows has CRLF
const { clubs } = JSON.parse(golden) as { clubs: string[] }

describe('the file of the clubs with access (#1375)', () => {
  it('is byte for byte what the publication reads, in whatever order the clubs come (repeating the export changes no byte)', () => {
    expect(clubsFileText(clubs)).toBe(golden)
    expect(clubsFileText([...clubs].reverse())).toBe(golden)
  })

  it('no clubs is a valid file, not an empty one', () => {
    expect(JSON.parse(clubsFileText([]))).toEqual({ format: 1, clubs: [] })
  })
})
