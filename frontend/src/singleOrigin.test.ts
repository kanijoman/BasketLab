/// <reference types="node" />
import { readdirSync, readFileSync } from 'node:fs'
import { join, relative, sep } from 'node:path'
import { describe, expect, it } from 'vitest'

// Issue #1166: a convention has ONE origin. The cost of a free throw in the possessions (0.44) was a literal in 8 files and two constants; it is `FT_POSSESSION_COST` of `lib/formulas.ts`, which takes it
// from `config/formulas.json` (the tracker's, `live_core.four_factors`). A ratchet: no source file but that one writes the number or defines its own constant.
const SRC = __dirname

function sources(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap(entry => {
    const path = join(dir, entry.name)
    if (entry.isDirectory()) return entry.name === 'test' ? [] : sources(path)
    return /\.tsx?$/.test(entry.name) && !/\.(test|generated)\.tsx?$/.test(entry.name) ? [path] : []
  })
}

const norm = (path: string) => relative(SRC, path).split(sep).join('/')
const code = (file: string) => readFileSync(file, 'utf-8').replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/.*$/gm, '')          // comments may say the number
const offenders = (pattern: RegExp) => sources(SRC).filter(f => norm(f) !== 'lib/formulas.ts' && pattern.test(code(f))).map(norm).sort()

describe('the cost of a free throw in the possessions', () => {
  it('is written as a number only in lib/formulas.ts', () => {
    expect(offenders(/(?<![\d.])0\.44(?!\d)/)).toEqual([])
  })

  it('has one constant, defined there and imported everywhere else', () => {
    expect(offenders(/(const|let)\s+FT_POSSESSION_COST\b/)).toEqual([])
  })
})
