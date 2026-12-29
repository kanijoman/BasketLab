import { renderHook, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const published = vi.hoisted(() => ({ publishedSectionsOf: vi.fn() }))
vi.mock('@/webdata/client', async importOriginal => ({ ...(await importOriginal<object>()), ...published }))

import { useVisibleNavGroups } from './useVisibleNav'
import { NAV_ITEMS } from './nav'
import { Queries } from '@/test/queries'

// Issue #780: a page that depends on a section of web-data is hidden while the competition does not have it published (no «próximamente»).
// everything a FEB competition has published but the sections of the pages added later (#780): Conexiones and the calendar
const ALL_BUT_THE_NEW_ONES = ['rows', 'derived', 'shots', 'rotations', 'matches', 'possessions', 'lineups', 'inout', 'reports']
const subPaths = (groups: ReturnType<typeof useVisibleNavGroups>) => groups.flatMap(g => g.items.map(i => i.subPath))

// #1271: the publication answers a moment later, as the network does; a test that only waited for the CALL saw the menu before the answer (empty) about once in many runs
const later = <T,>(value: T): Promise<T> => new Promise(resolve => setTimeout(() => resolve(value), 20))

beforeEach(() => {
  localStorage.clear()
  published.publishedSectionsOf.mockReset().mockImplementation(() => later(new Set(ALL_BUT_THE_NEW_ONES)))
})

describe('useVisibleNavGroups', () => {
  it('hides Conexiones, the preview of the match and the simulation of the league while the competition has not their sections published, and keeps every other page', async () => {
    const { result } = renderHook(() => useVisibleNavGroups('LF2'), { wrapper: Queries })
    await waitFor(() => expect(subPaths(result.current)).toHaveLength(NAV_ITEMS.length - 4))    // - Conexiones - the preview - the simulation - the summary, which is not in a group (#1271: the answer, not the call)
    expect(subPaths(result.current)).not.toContain('conexiones')
    expect(subPaths(result.current)).not.toContain('previa')
    expect(subPaths(result.current)).not.toContain('simulacion')
  })

  it('has no group without pages: «Competición» only has the simulation, so without the calendar the menu and the summary do not show its heading alone (#850)', async () => {
    const { result } = renderHook(() => useVisibleNavGroups('LF2'), { wrapper: Queries })
    await waitFor(() => expect(subPaths(result.current)).toHaveLength(NAV_ITEMS.length - 4))    // the menu of the answer (#1271): an empty one would pass the checks below
    expect(result.current.map(g => g.label)).not.toContain('Competición')
    expect(result.current.every(g => g.items.length > 0)).toBe(true)
  })

  it('has the group again when the calendar is published', async () => {
    published.publishedSectionsOf.mockResolvedValue(new Set(['rows', 'calendar']))
    const { result } = renderHook(() => useVisibleNavGroups('LF2'), { wrapper: Queries })
    await waitFor(() => expect(result.current.map(g => g.label)).toContain('Competición'))
  })

  it('shows the preview of the match and the simulation of the league when the competition has its calendar published (#849, #850)', async () => {
    published.publishedSectionsOf.mockResolvedValue(new Set(['rows', 'calendar']))
    const { result } = renderHook(() => useVisibleNavGroups('LF2'), { wrapper: Queries })
    await waitFor(() => expect(subPaths(result.current)).toContain('previa'))
    expect(subPaths(result.current)).toContain('simulacion')
    expect(subPaths(result.current)).not.toContain('conexiones')
  })

  it('shows it as soon as the publication has the section for that competition', async () => {
    published.publishedSectionsOf.mockResolvedValue(new Set(['rows', 'assist_connections']))
    const { result } = renderHook(() => useVisibleNavGroups('LF2'), { wrapper: Queries })
    await waitFor(() => expect(subPaths(result.current)).toContain('conexiones'))
  })

  it('does not show it while the publication is still being read (no flicker)', () => {
    published.publishedSectionsOf.mockReturnValue(new Promise(() => undefined))
    const { result } = renderHook(() => useVisibleNavGroups('LF2'), { wrapper: Queries })
    expect(subPaths(result.current)).not.toContain('conexiones')
  })

  it('a publication that cannot be read hides the page instead of breaking the menu', async () => {
    published.publishedSectionsOf.mockRejectedValue(new Error('down'))
    const { result } = renderHook(() => useVisibleNavGroups('LF2'), { wrapper: Queries })
    await waitFor(() => expect(published.publishedSectionsOf).toHaveBeenCalled())
    expect(subPaths(result.current)).not.toContain('conexiones')
  })

  it('asks again when the competition changes: a section is per competition', async () => {
    published.publishedSectionsOf.mockImplementation(async (c: string) => new Set(c === 'LF2' ? ['assist_connections'] : []))
    const { result, rerender } = renderHook(({ c }) => useVisibleNavGroups(c), { initialProps: { c: 'LF2' }, wrapper: Queries })
    await waitFor(() => expect(subPaths(result.current)).toContain('conexiones'))
    rerender({ c: 'OTHER' })
    await waitFor(() => expect(subPaths(result.current)).not.toContain('conexiones'))
  })
})
