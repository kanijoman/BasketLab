import { fireEvent, render, screen, within } from '@testing-library/react'
import { BASE_SECTIONS } from '@/test/sections'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
const published = vi.hoisted(() => ({ publishedSectionsOf: vi.fn() }))
vi.mock('@/webdata/client', async importOriginal => ({ ...(await importOriginal<object>()), ...published }))

import CollectionHub from './CollectionHub'
import { CollectionProvider } from '@/context/CollectionContext'
import * as client from '@/api/client'
import { NAV_GROUPS } from '@/lib/nav'
import { DataUnavailable } from '@/datasource/resolve'
import { Shell } from '@/test/queries'

const open = (name: string) => render(
  <MemoryRouter initialEntries={[`/${name}`]}>
    <Routes><Route path="/:collection" element={<CollectionProvider><CollectionHub /></CollectionProvider>} /></Routes>
  </MemoryRouter>, { wrapper: Shell })

function hub(name = 'LF2_2025_A') {
  vi.spyOn(client, 'getTeamStats').mockResolvedValue({ team_stats: [], opponent_stats: [] } as never)
  vi.spyOn(client, 'getPlayerStats').mockResolvedValue([] as never)
  open(name)
}

beforeEach(() => {
  published.publishedSectionsOf.mockReset().mockResolvedValue(new Set(BASE_SECTIONS))
})
afterEach(() => vi.restoreAllMocks())

// Issue #191 (U4): the summary of a competition is the cards of EVERY page, in the groups of the menu, each one a link.
describe('CollectionHub (issue #191)', () => {
  it('has a group per heading of the menu with a card for each of its pages, all of them links', async () => {
    hub()
    await screen.findByRole('heading', { level: 1 })
    await screen.findByRole('region', { name: 'Equipos' })                              // the cards appear once the publication has been read (#1100)
    for (const group of NAV_GROUPS) {
      const offered = group.items.filter(item => !item.requires || BASE_SECTIONS.includes(item.requires.section))      // the pages whose section is not published are not offered here (#780, below)
      if (!offered.length) {                                                           // a group whose pages all need one (Competición, #850) has no card until they are published
        expect(screen.queryByRole('region', { name: group.label })).toBeNull()
        continue
      }
      const section = screen.getByRole('region', { name: group.label })
      expect(within(section).getAllByRole('link')).toHaveLength(offered.length)
      for (const item of offered) {
        expect(within(section).getByRole('link', { name: new RegExp(item.title ?? item.label) })).toHaveAttribute('href', `/LF2_2025_A/${item.subPath}`)
      }
    }
  })

  it('the pages that had no card (pbp, multifase, partido, rotaciones) have it now', async () => {
    hub()
    await screen.findByRole('heading', { level: 1 })
    await screen.findByRole('region', { name: 'Equipos' })
    for (const page of ['pbp', 'multiphase', 'matches', 'rotaciones']) {
      expect(document.querySelector(`a[href="/LF2_2025_A/${page}"]`), page).not.toBeNull()
    }
  })
})

// Issue #780: the card of a page that needs a section of the publication appears only when the competition has it.
describe('CollectionHub: pages that need published data (issue #780)', () => {
  it('has no card for Conexiones while the competition has not the section published', async () => {
    hub()
    await screen.findByRole('heading', { level: 1 })
    await vi.waitFor(() => expect(published.publishedSectionsOf).toHaveBeenCalledWith('LF2_2025_A'))
    expect(document.querySelector('a[href="/LF2_2025_A/conexiones"]')).toBeNull()
  })

  it('has it once the publication has the section', async () => {
    published.publishedSectionsOf.mockResolvedValue(new Set([...BASE_SECTIONS, 'assist_connections']))
    hub()
    expect(await screen.findByRole('link', { name: /Conexiones de asistencia/ })).toHaveAttribute('href', '/LF2_2025_A/conexiones')
  })
})

describe('CollectionHub: the figures of the competition', () => {
  const TEAMS = { team_stats: [{ team_name: 'ALFA', offensive_rating: 104.2, possessions_per_game: 71 }, { team_name: 'BRAVO', offensive_rating: 98, possessions_per_game: 69 }], opponent_stats: [] }

  it('are its best scorer, its best attack, its pace and how many teams and players it has', async () => {
    vi.spyOn(client, 'getTeamStats').mockResolvedValue(TEAMS as never)
    vi.spyOn(client, 'getPlayerStats').mockResolvedValue([{ player_name: 'JUGADOR 1', points_per_game: 11 }, { player_name: 'JUGADOR 2', points_per_game: 18.4 }] as never)
    open('LF2_2025_A')
    expect((await screen.findByText('Máx. anotador')).closest('.card')).toHaveTextContent('18.4JUGADOR 2')
    expect(screen.getByText('Mejor OER').closest('.card')).toHaveTextContent('104.2ALFA')
    expect(screen.getByText('Ritmo medio').closest('.card')).toHaveTextContent('70.0')
    expect(screen.getAllByText('Equipos').map(e => e.closest('.card')?.textContent)).toContain('Equipos22 jugadores')
  })

  // #1432: without a connection they were simply not there
  it('that cannot be read are said to be so, and «Reintentar» brings them', async () => {
    vi.spyOn(client, 'getTeamStats').mockRejectedValueOnce(new DataUnavailable('No se pudo conectar con los datos publicados.')).mockResolvedValue(TEAMS as never)
    vi.spyOn(client, 'getPlayerStats').mockResolvedValue([])
    open('LF2_2025_A')
    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo conectar con los datos publicados.')
    fireEvent.click(screen.getByRole('button', { name: 'Reintentar' }))
    expect(await screen.findByText('Mejor OER')).toBeInTheDocument()
  })
})

// Issue #1133: the subtitle says where the competition comes from; an external one is not «FEB — Liga Nacional».
describe('CollectionHub: the source in the subtitle (issue #1133)', () => {
  it.each([
    ['LF2_2025_A', /FEB — Liga Nacional/],
    ['FBCYL_1A_2026_A', /FBCYL — Castilla y León/],
    ['NCAA_D1_2026_SEC', /^NCAA — /],
    ['FIBA_AMERICUP_2026', /^FIBA — /],
    ['ACB_LIGA_ENDESA_2025_2026', /^ACB — /],
  ])('%s', async (name, subtitle) => {
    hub(name)
    await screen.findByRole('heading', { level: 1 })
    expect(screen.getByText(subtitle)).toBeInTheDocument()
    if (!/FEB/.test(String(subtitle))) expect(screen.queryByText(/FEB — Liga Nacional/)).toBeNull()
  })
})
