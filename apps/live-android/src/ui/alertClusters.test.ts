import { describe, expect, it } from 'vitest'
import { ClusterClock } from './alertClusters'

// A cluster (#1262; decision of 4/12/2026): the alerts said within 30 s of game clock of the FIRST one of the cluster (not chained: #1177 measured that with ≈ 19 alerts in 10 minutes a chain
// swallows the whole game), in the same period. What the screen groups in one card.
describe('the cluster of an alert', () => {
  it('is the one of the first alert while the game is within 30 s of it, and a new one after', () => {
    const clock = new ClusterClock()
    const first = clock.of(100, 2, 'a')
    expect(clock.of(115, 2, 'b')).toBe(first)
    expect(clock.of(130, 2, 'c')).toBe(first)                  // 30 s: still in it
    expect(clock.of(131, 2, 'd')).not.toBe(first)
  })

  it('is measured from the first, not chained from the last', () => {
    const clock = new ClusterClock()
    const first = clock.of(0, 1, 'a')
    expect(clock.of(20, 1, 'b')).toBe(first)
    const next = clock.of(40, 1, 'c')                          // 20 s after the second one, 40 after the first
    expect(next).not.toBe(first)
    expect(clock.of(60, 1, 'd')).toBe(next)
  })

  it('does not cross a period, and starts again with a new match', () => {
    const clock = new ClusterClock()
    const first = clock.of(595, 1, 'a')
    expect(clock.of(605, 2, 'b')).not.toBe(first)
    const again = new ClusterClock()
    expect(again.of(595, 1, 'a')).toBe(first)                  // the id is the one of its first alert: the same alert, the same cluster
    clock.reset()
    expect(clock.of(606, 2, 'c')).not.toBe(clock.of(0, 1, 'x'))
  })
})
