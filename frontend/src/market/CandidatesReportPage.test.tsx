import { render, screen, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it } from 'vitest'
import CandidatesReportPage from './CandidatesReportPage'
import { resetCandidatesStore } from './candidatesStore'
import type { Candidate } from './candidates'
import { resetTalentData, setTalentBase } from './data'
import { LF2_KEY, serveTalentData, TALENT_BASE } from '@/test/talentDataHost'

/** The report of signings (#1320) over the REAL publication: ANA (feb:10100, FEB with her FBCYL twin), BEA (feb:10200), and the many «J1. ALPHA» players. */
const c = (id: string, over: Partial<Candidate> = {}): Candidate => ({ id, status: 'following', note: '', ...over })
const store = (list: Candidate[]) => localStorage.setItem('talent-candidates', JSON.stringify({ v: 1, list }))
const NOW = Date.UTC(2026, 11, 12, 10, 0, 0)

beforeEach(() => { localStorage.clear(); resetTalentData(); setTalentBase(TALENT_BASE); serveTalentData(); resetCandidatesStore() })

const open = () => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter><CandidatesReportPage now={NOW} /></MemoryRouter>
  </QueryClientProvider>,
)

describe('the report of signings (#1320)', () => {
  it('has a cover with the date and the sources, and one section per candidate in the order of the list', async () => {
    store([c('feb:10200', { note: 'Pedir vídeo' }), c('feb:10100')])
    open()
    const sections = await screen.findAllByRole('region', { name: /Candidato \d/ })
    expect(screen.getByRole('heading', { level: 2, name: /Informe de fichajes/ })).toBeInTheDocument()
    expect(screen.getByText(/12\/12\/2026/)).toBeInTheDocument()
    expect(sections.map(s => within(s).getByRole('heading', { level: 3 }).textContent)).toEqual(['BEA PRUEBA DOS', 'ANA PRUEBA UNO'])
    expect(within(sections[0]).getByText('Pedir vídeo')).toBeInTheDocument()
  })

  it('says what is not known as «Sin dato», never as a zero, for a candidate with no profile', async () => {
    store([c('feb:99999')])                    // nobody in the publication
    open()
    const section = await screen.findByRole('region', { name: /Candidato 1/ })
    expect(within(section).getByText(/Sin datos publicados/)).toBeInTheDocument()
    expect(within(section).queryByText(/^0(\.0)?$/)).not.toBeInTheDocument()
  })

  it('says the team is missing when «Mi equipo» has not been chosen, instead of inventing a fit', async () => {
    store([c('feb:10200')])
    open()
    expect((await screen.findAllByText(/No has elegido tu equipo/)).length).toBeGreaterThan(0)
  })

  it('names the team and the holes it looks to fill on the cover when «Mi equipo» is chosen', async () => {
    localStorage.setItem('talent-my-team', JSON.stringify({ comp: LF2_KEY, team: '101' }))
    store([c('feb:10200')])
    open()
    expect(await screen.findByText(/Equipo:/)).toBeInTheDocument()
    expect(screen.getByText(/Huecos que busca cubrir:/)).toBeInTheDocument()
  })

  it('leaves out the discarded ones and says how many', async () => {
    store([c('feb:10200'), c('feb:10100', { status: 'discarded' })])
    open()
    expect(await screen.findAllByRole('region', { name: /Candidato \d/ })).toHaveLength(1)
    expect(screen.getByText(/1 descartado no incluido/)).toBeInTheDocument()
  })

  it('is the same content on two runs', async () => {
    store([c('feb:10200'), c('feb:10100')])
    const first = open(); await screen.findAllByRole('region', { name: /Candidato \d/ })
    const a = first.container.querySelector('[data-report]')!.textContent
    first.unmount()
    const second = open(); await screen.findAllByRole('region', { name: /Candidato \d/ })
    expect(second.container.querySelector('[data-report]')!.textContent).toBe(a)
  })

  it('keeps every candidate of a long list and marks each section as a place where a PDF page may break', async () => {
    store(['feb:10101', 'feb:10201', 'feb:10100', 'feb:10200', 'feb:99991', 'feb:99992', 'feb:99993', 'feb:99994', 'feb:99995', 'feb:99996', 'feb:99997', 'feb:99998'].map(id => c(id)))
    open()
    const sections = await screen.findAllByRole('region', { name: /Candidato \d/ })
    expect(sections).toHaveLength(12)
    for (const s of sections) expect(s).toHaveAttribute('data-pdf-break')
  })

  it('reports a person who plays in FBCYL as well as one of FEB', async () => {
    store([c('fbcyl:34001-00')])
    open()
    const section = await screen.findByRole('region', { name: /Candidato 1/ })
    expect(within(section).queryByText(/Sin datos publicados/)).not.toBeInTheDocument()
    expect(within(section).getByText(/Posición/)).toBeInTheDocument()
  })

  it('says there is nothing to report with an empty list', async () => {
    open()
    expect(await screen.findByText(/No hay candidatos/)).toBeInTheDocument()
  })
})
