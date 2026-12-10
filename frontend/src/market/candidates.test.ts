import { beforeEach, describe, expect, it, vi } from 'vitest'
import { addCandidate, canonicalCandidates, candidateIds, isCandidate, MAX_CANDIDATES, MAX_NOTE, moveCandidate, parseCandidates, removeCandidate, setNote, setStatus, tidyNote, type Candidate } from './candidates'
import { forgetCandidates, recallCandidates, rememberCandidates } from './candidatesMemory'

const c = (id: string, over: Partial<Candidate> = {}): Candidate => ({ id, status: 'following', note: '', ...over })

describe('the list of candidates (#1319)', () => {
  it('adds a person once, following, at the end; adding again changes nothing', () => {
    const one = addCandidate([], 'feb:1')
    expect(one.list).toEqual([c('feb:1')])
    const two = addCandidate(one.list, 'feb:2')
    expect(two.list.map(x => x.id)).toEqual(['feb:1', 'feb:2'])
    expect(addCandidate(two.list, 'feb:1').list).toEqual(two.list)
  })

  it('does not grow beyond the limit and says so', () => {
    const full = Array.from({ length: MAX_CANDIDATES }, (_, i) => c(`feb:${i}`))
    const result = addCandidate(full, 'feb:new')
    expect(result.list).toEqual(full)
    expect(result.full).toBe(true)
    expect(addCandidate(full.slice(1), 'feb:new').full).toBe(false)
  })

  it('removes, and removing who is not there changes nothing', () => {
    expect(removeCandidate([c('feb:1'), c('feb:2')], 'feb:1')).toEqual([c('feb:2')])
    expect(removeCandidate([c('feb:1')], 'feb:9')).toEqual([c('feb:1')])
  })

  it('changes the status of one and only one', () => {
    const list = setStatus([c('feb:1'), c('feb:2')], 'feb:2', 'discarded')
    expect(list.map(x => x.status)).toEqual(['following', 'discarded'])
    expect(setStatus(list, 'feb:9', 'discarded')).toEqual(list)
  })

  it('keeps a note cut at the limit and does not trim while it is typed (a space at the end survives until the next letter); tidying trims it and a blank one is no note', () => {
    expect(setNote([c('feb:1')], 'feb:1', 'buen ')[0].note).toBe('buen ')
    expect(setNote([c('feb:1')], 'feb:1', 'x'.repeat(MAX_NOTE + 50))[0].note).toHaveLength(MAX_NOTE)
    expect(tidyNote([c('feb:1', { note: '  buen tiro  ' })], 'feb:1')[0].note).toBe('buen tiro')
    expect(tidyNote([c('feb:1', { note: '   ' })], 'feb:1')[0].note).toBe('')
    expect(tidyNote([c('feb:1', { note: 'a ' })], 'feb:9')[0].note).toBe('a ')
  })

  it('moves one place up or down and stops at the ends', () => {
    const list = [c('feb:1'), c('feb:2'), c('feb:3')]
    expect(moveCandidate(list, 'feb:2', -1).map(x => x.id)).toEqual(['feb:2', 'feb:1', 'feb:3'])
    expect(moveCandidate(list, 'feb:2', 1).map(x => x.id)).toEqual(['feb:1', 'feb:3', 'feb:2'])
    expect(moveCandidate(list, 'feb:1', -1)).toEqual(list)
    expect(moveCandidate(list, 'feb:3', 1)).toEqual(list)
    expect(moveCandidate(list, 'feb:9', 1)).toEqual(list)
  })

  it('knows a FBCYL player linked to a FEB person as the same candidate', () => {
    const links = { 'fbcyl:abc': 'feb:7' }
    expect(isCandidate([c('feb:7')], 'fbcyl:abc', links)).toBe(true)
    expect(isCandidate([c('fbcyl:abc')], 'feb:7', links)).toBe(true)
    expect(isCandidate([c('feb:7')], 'feb:8', links)).toBe(false)
  })

  it('shows a linked person once, in the place of the first of the two, keeping the first status and the first note found', () => {
    const links = { 'fbcyl:abc': 'feb:7' }
    const list = [c('fbcyl:abc', { status: 'discarded', note: 'de cadete' }), c('feb:1'), c('feb:7', { note: 'de sénior' })]
    expect(canonicalCandidates(list, links)).toEqual([c('feb:7', { status: 'discarded', note: 'de cadete' }), c('feb:1')])
    expect(canonicalCandidates(list, {})).toEqual(list)
  })

  it('lists the ids in order', () => { expect(candidateIds([c('feb:2'), c('feb:1')])).toEqual(['feb:2', 'feb:1']) })
})

describe('what is read back from the browser', () => {
  it('takes a valid list and drops what is damaged, repeated or over the limit', () => {
    const raw = { v: 1, list: [{ id: 'feb:1', status: 'following', note: 'ok' }, { id: 'feb:1', status: 'discarded', note: 'repetido' }, { id: 5 }, null, 'x', { id: 'feb:2', status: 'raro', note: 3 }] }
    expect(parseCandidates(raw)).toEqual([c('feb:1', { note: 'ok' }), c('feb:2')])
    expect(parseCandidates(Array.from({ length: MAX_CANDIDATES + 5 }, (_, i) => ({ id: `feb:${i}` })))).toHaveLength(0)       // not the format: a bare array is not ours
    expect(parseCandidates({ v: 1, list: Array.from({ length: MAX_CANDIDATES + 5 }, (_, i) => ({ id: `feb:${i}`, status: 'following', note: '' })) })).toHaveLength(MAX_CANDIDATES)
  })

  it.each([null, undefined, 3, 'text', [], {}, { v: 2, list: [] }, { v: 1, list: 'no' }])('reads %j as an empty list', raw => { expect(parseCandidates(raw)).toEqual([]) })
})

describe('the memory of this browser', () => {
  beforeEach(() => { localStorage.clear(); vi.restoreAllMocks() })

  it('remembers the list across reads and forgets it', () => {
    expect(recallCandidates()).toEqual([])
    rememberCandidates([c('feb:1', { note: 'n' }), c('feb:2', { status: 'discarded' })])
    expect(recallCandidates()).toEqual([c('feb:1', { note: 'n' }), c('feb:2', { status: 'discarded' })])
    forgetCandidates()
    expect(recallCandidates()).toEqual([])
  })

  it('an empty list leaves no key behind', () => {
    rememberCandidates([c('feb:1')])
    rememberCandidates([])
    expect(localStorage.length).toBe(0)
  })

  it('a damaged value is an empty list, not an error', () => {
    localStorage.setItem('talent-candidates', '{not json')
    expect(recallCandidates()).toEqual([])
  })

  it('blocked storage does not break the page: nothing is remembered, nothing throws', () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => { throw new Error('blocked') })
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('blocked') })
    expect(recallCandidates()).toEqual([])
    expect(() => rememberCandidates([c('feb:1')])).not.toThrow()
  })
})
