import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { beforeEach, describe, expect, it } from 'vitest'
import CandidatesPage from './CandidatesPage'
import { resetCandidatesStore } from './candidatesStore'
import { loadIdentities, resetTalentData, setTalentBase } from './data'
import { MAX_CANDIDATES, type Candidate } from './candidates'
import { serveTalentData, TALENT_BASE } from '@/test/talentDataHost'

/** The page of candidates (#1319) over the REAL publication of the exporter: ANA (feb:10100, with a FBCYL twin linked to her) and BEA (feb:10200). */
const ANA = 'feb:10100'
const BEA = 'feb:10200'
const KEY = 'talent-candidates'
const c = (id: string, over: Partial<Candidate> = {}): Candidate => ({ id, status: 'following', note: '', ...over })
const store = (list: Candidate[]) => localStorage.setItem(KEY, JSON.stringify({ v: 1, list }))
const stored = (): Candidate[] => JSON.parse(localStorage.getItem(KEY) ?? '{"list":[]}').list

beforeEach(() => { localStorage.clear(); resetTalentData(); setTalentBase(TALENT_BASE); serveTalentData(); resetCandidatesStore() })

const Where = () => <p data-testid="where">{useLocation().pathname + useLocation().search}</p>
const open = () => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter initialEntries={['/candidatos']}>
      <Routes><Route path="/candidatos" element={<CandidatesPage />} /><Route path="*" element={<><p>otra página</p><Where /></>} /></Routes>
    </MemoryRouter>
  </QueryClientProvider>,
)
const rowOf = (name: RegExp) => screen.getByRole('link', { name }).closest('li')!

describe('the page of candidates', () => {
  it('with nobody followed says so and shows the way to the search', async () => {
    open()
    expect(await screen.findByText(/Todavía no sigues a nadie/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Ir al buscador/ })).toHaveAttribute('href', '/')
  })

  it('lists each candidate with his name, position, age, team and competition from the published data, and says the list is kept in this browser', async () => {
    store([c(ANA), c(BEA)])
    open()
    const ana = await screen.findByRole('link', { name: /ANA PRUEBA UNO/ })
    expect(ana).toHaveAttribute('href', `/jugador/${encodeURIComponent(ANA)}`)
    const bea = rowOf(/BEA PRUEBA DOS/)
    expect(within(bea).getByText(/BRAVO · L\.F\.-2/)).toBeInTheDocument()
    expect(within(bea).getByText(/24 años/)).toBeInTheDocument()
    expect(within(bea).getByText(/Alero/)).toBeInTheDocument()
    expect(within(rowOf(/ANA PRUEBA UNO/)).getByText(/Base/)).toBeInTheDocument()
    expect(screen.getByText(/se guarda en este navegador/i)).toBeInTheDocument()
  })

  it('says how far each datum of the bio can be trusted, as the profile does (#1316)', async () => {
    store([c(ANA)])
    open()
    await screen.findByRole('link', { name: /ANA PRUEBA UNO/ })
    expect(within(rowOf(/ANA PRUEBA UNO/)).getByText(/Declarada por el club|Verificado en varias fuentes|Una sola fuente|Corregido por el staff/)).toBeInTheDocument()
  })

  it('discards and follows again, and the state is kept in the browser', async () => {
    store([c(ANA)])
    open()
    await screen.findByRole('link', { name: /ANA PRUEBA UNO/ })
    await userEvent.click(screen.getByRole('button', { name: /Descartar a ANA PRUEBA UNO/ }))
    expect(stored()).toEqual([c(ANA, { status: 'discarded' })])
    expect(within(rowOf(/ANA PRUEBA UNO/)).getByText('Descartado')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Volver a seguir a ANA PRUEBA UNO/ }))
    expect(stored()[0].status).toBe('following')
  })

  it('hides the discarded when asked and shows how many are hidden', async () => {
    store([c(ANA, { status: 'discarded' }), c(BEA)])
    open()
    await screen.findByRole('link', { name: /BEA PRUEBA DOS/ })
    await userEvent.click(screen.getByRole('checkbox', { name: /Ocultar descartados/ }))
    expect(screen.queryByRole('link', { name: /ANA PRUEBA UNO/ })).toBeNull()
    expect(screen.getByText(/1 descartado oculto/)).toBeInTheDocument()
  })

  it('keeps the note of a candidate', async () => {
    store([c(ANA)])
    open()
    await screen.findByRole('link', { name: /ANA PRUEBA UNO/ })
    const note = screen.getByRole('textbox', { name: /Nota sobre ANA PRUEBA UNO/ })
    await userEvent.type(note, 'buen tiro ')
    expect(note).toHaveValue('buen tiro ')                                      // a space at the end survives while typing
    expect(stored()[0].note).toBe('buen tiro ')
    await userEvent.tab()
    expect(stored()[0].note).toBe('buen tiro')                                  // and is trimmed when the field is left
  })

  it('removes a candidate and, when it was the last, goes back to the empty state', async () => {
    store([c(ANA), c(BEA)])
    open()
    await screen.findByRole('link', { name: /ANA PRUEBA UNO/ })
    await userEvent.click(screen.getByRole('button', { name: /Quitar a ANA PRUEBA UNO/ }))
    expect(stored().map(x => x.id)).toEqual([BEA])
    await userEvent.click(screen.getByRole('button', { name: /Quitar a BEA PRUEBA DOS/ }))
    expect(await screen.findByText(/Todavía no sigues a nadie/)).toBeInTheDocument()
    expect(localStorage.getItem(KEY)).toBeNull()
  })

  it('moves a candidate up and down, and the first cannot go up nor the last down', async () => {
    store([c(ANA), c(BEA)])
    open()
    await screen.findByRole('link', { name: /ANA PRUEBA UNO/ })
    expect(screen.getByRole('button', { name: /Subir a ANA PRUEBA UNO/ })).toBeDisabled()
    expect(screen.getByRole('button', { name: /Bajar a BEA PRUEBA DOS/ })).toBeDisabled()
    await userEvent.click(screen.getByRole('button', { name: /Bajar a ANA PRUEBA UNO/ }))
    expect(stored().map(x => x.id)).toEqual([BEA, ANA])
    expect(screen.getAllByRole('link', { name: /PRUEBA/ }).map(l => l.textContent)).toEqual([expect.stringMatching(/BEA/), expect.stringMatching(/ANA/)])
  })

  it('sends up to three to the comparator and says why a fourth cannot be chosen', async () => {
    store([c(ANA), c(BEA)])
    open()
    await screen.findByRole('link', { name: /ANA PRUEBA UNO/ })
    expect(screen.queryByRole('link', { name: /^Comparar \d/ })).toBeNull()
    await userEvent.click(screen.getByRole('checkbox', { name: /Comparar a ANA PRUEBA UNO/ }))
    await userEvent.click(screen.getByRole('checkbox', { name: /Comparar a BEA PRUEBA DOS/ }))
    expect(screen.getByRole('link', { name: /Comparar 2 jugadores/ })).toHaveAttribute('href', `/comparar?j=${encodeURIComponent(`${ANA},${BEA}`)}`)
  })

  it('does not offer a fourth player to the comparator', async () => {
    store([c(ANA), c(BEA), c('feb:10101'), c('feb:10201')])
    open()
    await screen.findByRole('link', { name: /ANA PRUEBA UNO/ })
    const boxes = screen.getAllByRole('checkbox', { name: /Comparar a/ })
    for (const box of boxes.slice(0, 3)) await userEvent.click(box)
    expect(boxes[3]).toBeDisabled()
  })

  it('shows a FBCYL player linked to a FEB person once, as the FEB person', async () => {
    const twin = Object.entries((await loadIdentities()).links).find(([, feb]) => feb === ANA)?.[0]
    expect(twin).toBeTruthy()
    store([c(twin!, { note: 'cadete' }), c(BEA), c(ANA)])
    open()
    await screen.findByRole('link', { name: /ANA PRUEBA UNO/ })
    expect(screen.getAllByRole('link', { name: /ANA PRUEBA UNO/ })).toHaveLength(1)
    expect(screen.getByRole('textbox', { name: /Nota sobre ANA PRUEBA UNO/ })).toHaveValue('cadete')
  })

  it('keeps a candidate that has no published data, says so and still lets it go', async () => {
    store([c('feb:99999')])
    open()
    expect(await screen.findByText(/Sin datos publicados/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Quitar a feb:99999/ }))
    expect(await screen.findByText(/Todavía no sigues a nadie/)).toBeInTheDocument()
  })

  it('says it when the list is full of people the data do not know and stays usable', async () => {
    store(Array.from({ length: MAX_CANDIDATES }, (_, i) => c(`feb:9${String(i).padStart(4, '0')}`)))
    open()
    expect(await screen.findByText(new RegExp(`${MAX_CANDIDATES} candidatos`))).toBeInTheDocument()
  })

  it('goes to the profile of the candidate', async () => {
    store([c(ANA)])
    open()
    await userEvent.click(await screen.findByRole('link', { name: /ANA PRUEBA UNO/ }))
    await waitFor(() => expect(screen.getByTestId('where')).toHaveTextContent(`/jugador/${encodeURIComponent(ANA)}`))
  })

  it('links to the report of signings once there are candidates', async () => {
    store([c(BEA)])
    open()
    expect(await screen.findByRole('link', { name: /Informe de fichajes/ })).toHaveAttribute('href', '/candidatos/informe')
  })
})
