import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it } from 'vitest'
import MarketApp from './MarketApp'
import { resetCandidatesStore } from './candidatesStore'
import { resetTalentData, setTalentBase } from './data'
import { serveTalentData, TALENT_BASE } from '@/test/talentDataHost'

beforeEach(() => { localStorage.clear(); resetCandidatesStore(); resetTalentData(); setTalentBase(TALENT_BASE); serveTalentData().override['index.json'] = null })        // nothing published

const at = (path: string) => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter initialEntries={[path]}><MarketApp /></MemoryRouter></QueryClientProvider>)

describe('BasketLab Talent (shell, #877)', () => {
  it('opens on the search and says there is no data published yet', async () => {
    at('/')
    expect(await screen.findByRole('heading', { level: 1, name: /Buscador de jugadores/ })).toBeInTheDocument()
    expect(await screen.findByText(/Aún no hay datos de jugadores publicados/)).toBeInTheDocument()
  })

  it('sends any other address to the search instead of an empty page', async () => {
    at('/no-existe/de/verdad')
    expect(await screen.findByRole('heading', { level: 1, name: /Buscador de jugadores/ })).toBeInTheDocument()
  })

  it('opens the profile of a player at /jugador/<id>, and the search does not swallow it (#880)', async () => {
    at('/jugador/feb%3A10100')
    expect(await screen.findByText(/Aún no hay datos de jugadores publicados/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Volver al buscador/ })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { level: 1, name: /Buscador de jugadores/ })).not.toBeInTheDocument()
  })

  it('opens the comparator at /comparar and the search does not swallow it (#881)', async () => {
    at('/comparar?j=feb%3A10100,feb%3A10200')
    expect(await screen.findByText(/Aún no hay datos de jugadores publicados/)).toBeInTheDocument()
    expect(screen.queryByRole('heading', { level: 1, name: /Buscador de jugadores/ })).not.toBeInTheDocument()
  })

  it('opens the list of candidates at /candidatos and the navigation shows how many are followed (#1319)', async () => {
    localStorage.setItem('talent-candidates', JSON.stringify({ v: 1, list: [{ id: 'feb:1', status: 'following', note: '' }, { id: 'feb:2', status: 'discarded', note: '' }] }))
    at('/candidatos')
    const nav = screen.getByRole('navigation', { name: 'Principal' })
    expect(within(nav).getByRole('link', { name: /Candidatos/ })).toHaveAttribute('aria-current', 'page')
    expect(within(nav).getByRole('link', { name: /Candidatos/ })).toHaveTextContent('(2)')
    expect(screen.queryByRole('heading', { level: 1, name: /Buscador de jugadores/ })).not.toBeInTheDocument()
  })

  it('has a main navigation with the search and the comparator, marking the one you are in (#1007)', async () => {
    at('/comparar')
    const nav = screen.getByRole('navigation', { name: 'Principal' })
    expect(within(nav).getByRole('link', { name: 'Comparar' })).toHaveAttribute('aria-current', 'page')
    expect(within(nav).getByRole('link', { name: 'Buscar' })).not.toHaveAttribute('aria-current')
    await userEvent.click(within(nav).getByRole('link', { name: 'Buscar' }))
    expect(await screen.findByRole('heading', { level: 1, name: /Buscador de jugadores/ })).toBeInTheDocument()
    expect(within(nav).getByRole('link', { name: 'Buscar' })).toHaveAttribute('aria-current', 'page')
  })

  it('opens «Mi equipo» at /mi-equipo and marks it in the navigation (#882)', async () => {
    at('/mi-equipo')
    expect(within(screen.getByRole('navigation', { name: 'Principal' })).getByRole('link', { name: 'Mi equipo' })).toHaveAttribute('aria-current', 'page')
    expect(await screen.findByText(/Aún no hay datos de jugadores publicados/)).toBeInTheDocument()
  })

  it('brings the comparison back when you go away and come back to the comparator (#1007)', async () => {
    sessionStorage.setItem('talent-compare', JSON.stringify(['feb:10100', 'feb:10200']))
    at('/')
    expect(within(screen.getByRole('navigation', { name: 'Principal' })).getByRole('link', { name: 'Comparar' })).toHaveAttribute('href', '/comparar?j=feb%3A10100%2Cfeb%3A10200')
  })

  it('has a skip link and a main landmark like the rest of the suite (keyboard and screen readers)', () => {
    at('/')
    expect(screen.getByRole('main')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Saltar al contenido/i })).toHaveAttribute('href', '#contenido')
  })

  it('shows the mark of Talent (ball and lens) in the header, not the trend mark of Analytics (#901)', () => {
    const { container } = at('/')
    const src = container.querySelector('header img')?.getAttribute('src') ?? ''
    const svg = src.startsWith('data:image/svg+xml;base64,') ? atob(src.split(',')[1]) : src         // Vite inlines small SVGs
    expect(svg).toContain('data-part="lens"')
    expect(svg).not.toContain('M 8 70 L 32 58 L 48 64 L 80 34')
  })
})
