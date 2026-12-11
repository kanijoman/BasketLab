import { describe, expect, it } from 'vitest'
import registry from '@config/sources.json'
import { can, personId, sourceOfPerson, SOURCES, TALENT_LEAGUES } from './sources'

/** The registry of the sources (#1162), the same file Python reads: how the people of each are named and what each can do. */
describe('the sources', () => {
  it('give each person id back to its source and a person without a known prefix to none', () => {
    for (const name of Object.keys(SOURCES)) expect(sourceOfPerson(personId(name, 'abc-1'))).toBe(name)
    expect(personId('fbcyl', 'u1')).toBe('fbcyl:u1')
    for (const bad of ['', '10100', 'nope:1', 'FEB:1', 'feb']) expect(sourceOfPerson(bad)).toBeNull()
  })

  it('are the ones of the file, and the leagues of Talent are the sources that publish it', () => {
    expect(SOURCES).toEqual(registry.sources)
    expect(TALENT_LEAGUES).toEqual(['feb', 'fbcyl', 'ncaa', 'fiba'])
    expect(can('fbcyl', 'live_rosters')).toBe(false)
    expect(() => can('nba', 'talent')).toThrow()
  })
})
