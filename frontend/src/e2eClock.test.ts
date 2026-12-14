/// <reference types="node" />
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

// Issue #1352: the e2e of the web read a publication that is a capture of one day (the fixtures league, the LF Challenge…) and the pages compare it with the clock («next match», the notice of
// freshness). With the real clock they pass the day they are written and fail when the matches of the capture are in the past (previa.spec.ts, 12/12/2026). A spec that serves a publication
// sets the browser's clock on the day of the capture, in the spec itself or in the shared `servePublication` (e2e/publication.ts).
const E2E = join(__dirname, '..', 'e2e')
const serves = /servePublication|raw\.githubusercontent/
const freezes = /page\.clock\.setFixedTime\(|startClockAt\(/
const specs = readdirSync(E2E).filter(name => name.endsWith('.spec.ts'))

describe('the e2e that serve a publication freeze the clock (#1352)', () => {
  const shared = readFileSync(join(E2E, 'publication.ts'), 'utf8')

  it.each(specs.filter(name => serves.test(readFileSync(join(E2E, name), 'utf8'))))('%s', name => {
    const code = readFileSync(join(E2E, name), 'utf8')
    const sharedClock = /from '\.\/publication'/.test(code) && freezes.test(shared)
    expect(freezes.test(code) || sharedClock, `${name} serves a publication with the real clock: set it on the day of the capture (startClockAt of e2e/publication.ts or page.clock.setFixedTime)`).toBe(true)
  })

  it('finds the specs it is about (a renamed folder would make the check empty)', () => {
    expect(specs.filter(name => serves.test(readFileSync(join(E2E, name), 'utf8'))).length).toBeGreaterThanOrEqual(6)
  })
})
