import { render, screen, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { TRUST_LABEL } from './bioTrust'
import { ENOUGH_MINUTES } from './enoughMinutes'
import GuidePage from './GuidePage'

/** The guide of Talent (#1378): what each page is and how to read the data, in the words the pages use. */
beforeEach(() => { vi.stubGlobal('fetch', vi.fn(async () => new Response('not found', { status: 404 }))) })          // no server: it is read without a session too
afterEach(() => { vi.unstubAllGlobals() })
const open = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter><GuidePage /></MemoryRouter></QueryClientProvider>)

describe('the guide of Talent (#1378)', () => {
  it('says what a percentile is and is not, who counts in it and what is only an estimate', () => {
    open()
    const read = screen.getByRole('region', { name: 'Cómo leer los datos' })
    expect(read).toHaveTextContent(/80.*mejor que 8 de cada 10 jugadores de su competición/)
    expect(read).toHaveTextContent(/no se compara entre competiciones/i)
    expect(read).toHaveTextContent(ENOUGH_MINUTES)                                                   // the rule itself, not a copy that gets old
    expect(read).toHaveTextContent(/no es una promesa/)
  })

  it('explains every label of trust as the profile says it, and that a dash is «no data» and never a zero', () => {
    open()
    const trust = screen.getByRole('region', { name: 'Cuánto fiarte de un dato personal' })
    for (const { text, title } of Object.values(TRUST_LABEL)) {
      const item = within(trust).getByText(text).closest('div')!
      expect(item).toHaveTextContent(title)
    }
    expect(trust).toHaveTextContent(/nunca es un cero/i)
  })

  it('the way out is at the top: who comes in for the first time goes on to the search without reaching the end', () => {
    open()
    expect(screen.getByRole('link', { name: 'Ir al buscador' })).toHaveAttribute('href', '/')
  })

  it('does not explain to a reader the pages they do not have', () => {
    open()
    expect(within(screen.getByRole('list', { name: 'Pantallas de Talent' })).getAllByRole('link').map(a => a.textContent)).toEqual(['Buscar', 'Candidatos', 'Comparar', 'Mi equipo', 'Revisión'])
  })
})
