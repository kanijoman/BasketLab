// @vitest-environment node
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { linksFileText } from './linksFile'

/** `decisions/links.json` as the pipeline writes it (#1369): the golden file is shared with `tests/test_staff_links_golden.py`, which makes `link_decisions.py` produce the same bytes. */
const golden = readFileSync(new URL('../../../../tests/fixtures/staff_links_decisions.json', import.meta.url), 'utf-8').replace(/\r\n/g, '\n')      // a checkout of Windows has CRLF
const { decisions } = JSON.parse(golden) as { decisions: Array<Record<string, string>> }

describe('the links file of the staff export (#1369)', () => {
  it('is byte for byte what the pipeline writes: sorted, one-space indent, accents kept, no timestamp, a final newline', () => {
    expect(linksFileText(decisions as never)).toBe(golden)
  })

  it('does not depend on the order the decisions come in (repeating the export changes no byte)', () => {
    expect(linksFileText([...decisions].reverse() as never)).toBe(golden)
  })

  it('no decisions is a valid file, not an empty one', () => {
    expect(JSON.parse(linksFileText([]))).toEqual({ format: 1, decisions: [] })
  })
})
