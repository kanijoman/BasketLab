import { render, screen, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as data from './data'
import { resetTalentData, setTalentBase } from './data'
import ReviewQueuePage from './ReviewQueuePage'
import type { ReviewCandidate, ReviewItem, ReviewQueueDocument } from './reviewQueue'
import { readTalent, serveTalentData, TALENT_BASE } from '@/test/talentDataHost'
import type { WebDataHost } from '@/test/webDataHost'

/** The queue of the staff (#980) as anybody reads it: the publication of `talent-data` has it under `review`, and the one of the vectors (made by the exporter) has every case the page draws. */
let host: WebDataHost
beforeEach(() => { localStorage.clear(); sessionStorage.clear(); resetTalentData(); setTalentBase(TALENT_BASE); host = serveTalentData() })
afterEach(() => { vi.restoreAllMocks() })          // a spied loader must not answer the next test

const open = () => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter><ReviewQueuePage /></MemoryRouter>
  </QueryClientProvider>,
)
const withoutQueue = () => JSON.stringify({ ...JSON.parse(readTalent('index.json')), review: undefined })
const caseOf = async (name: string) => (await screen.findByRole('heading', { level: 3, name: new RegExp(name) })).closest('li')!
const candidate = (row: HTMLElement, name: string) => within(row).getByText(name).closest('li')!
/** A document made by hand, for what the vectors do not have. */
const serve = (sources: ReviewQueueDocument['sources']) => vi.spyOn(data, 'loadReviewQueue').mockResolvedValue({ format: 2, sources })
const person = (over: Partial<ReviewCandidate> = {}): ReviewCandidate => ({ feb: 'feb:7', name: 'ANA LOPEZ DIAZ', birth: null, trail: [], shared: [], ...over })
const player = (over: Partial<ReviewItem> = {}): ReviewItem => ({ external: 'fbcyl:1', name: 'ANA LÓPEZ', birth: null, clubs: [], method: 'name', trail: [], candidates: [person()], ...over })

describe('the review queue page (#980)', () => {
  it('says there is nothing to review when the publication has no queue', async () => {
    host.override['index.json'] = withoutQueue()
    open()
    expect(await screen.findByText('No hay enlaces pendientes de revisión.')).toBeInTheDocument()
  })

  it('lists who waits, by source, with what the rule compared; what the staff already decided does not wait', async () => {
    open()
    expect(await screen.findByRole('heading', { level: 2, name: 'FBCYL: 2 jugadores por revisar' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 2, name: 'FIBA: 1 jugador por revisar' })).toBeInTheDocument()
    expect(screen.getByText('La regla automática compara solo el nombre.')).toBeInTheDocument()
    expect(screen.getByText('La regla automática compara la fecha de nacimiento y el nombre.')).toBeInTheDocument()
    expect(screen.queryByText(/JUGADOR04 ALFA04/)).not.toBeInTheDocument()
  })

  it('says of the player and of each candidate what it takes to decide, and opens each profile in another tab (#1401)', async () => {
    open()
    const row = await caseOf('JUGADOR01 BRAVO01 PEREZ')
    expect(within(row).getByText('BRAVO · Primera Nacional Femenina · 2026/2027')).toBeInTheDocument()
    const mine = within(row).getByRole('link', { name: /JUGADOR01 BRAVO01 PEREZ/ })
    expect([mine.getAttribute('href'), mine.getAttribute('target')]).toEqual(['/jugador/fbcyl%3A34002-01', '_blank'])
    const played = candidate(row, 'J1. ALPHA')
    expect(within(played).getByRole('link', { name: /J1\. ALPHA.*otra pestaña/ })).toHaveAttribute('href', '/jugador/feb%3A10101')
    expect(played).toHaveTextContent('ALPHA · L.F.-2 · 2025/2026')
    expect(played).toHaveTextContent('Ningún club en común')
    const ana = await caseOf('JUGADOR02 CARLOS02 PEREZ')
    expect(candidate(ana, 'ANA PRUEBA UNO')).toHaveTextContent('Nacimiento: 2004-05-06')
    expect(candidate(ana, 'J2. ALPHA')).toHaveTextContent('Con otros ids de FEB: feb:10199')
  })

  it('a candidate on a roster who never played has a name to decide on, and no profile to open (regression of #1401: it showed only the number)', async () => {
    open()
    const bench = candidate(await caseOf('JUGADOR01 BRAVO01 PEREZ'), 'CARLA PRUEBA TRES')
    expect(bench).toHaveTextContent('Nacimiento: 2006-02-01')
    expect(bench).toHaveTextContent('BRAVO · en plantilla, sin partidos · 2025/2026')
    expect(bench).toHaveTextContent('Club en común: BRAVO')
    expect(within(bench).queryByRole('link')).not.toBeInTheDocument()
    expect(within(await caseOf('BEATRIZ PRUEBA')).queryByRole('link', { name: /BEATRIZ PRUEBA/ })).not.toBeInTheDocument()          // a player with no published row
  })

  it('warns that a candidate already is another player of the same source', async () => {
    open()
    const row = await caseOf('JUGADOR02 CARLOS02 PEREZ')
    expect(candidate(row, 'ANA PRUEBA UNO')).toHaveTextContent('Ya enlazada en FBCYL como JUGADOR08 DELTA08 PEREZ')
    expect(candidate(row, 'J2. ALPHA')).not.toHaveTextContent('Ya enlazada')
  })

  it('lists the NCAA players too, with what the rule saw in Spanish and not the words of the code (#1338)', async () => {
    serve({ ncaa: { items: [player({ external: 'ncaa:7', name: 'Silvia Gonzalez', method: 'name+origin+age', candidates: [person({ shared: ['name', 'country', 'age', 'continuity'] })] })] } })
    open()
    const section = (await screen.findByRole('heading', { name: /NCAA/ })).closest('section')!
    expect(section).toHaveTextContent('La regla automática compara el nombre, el país de origen y la edad.')
    expect(section).toHaveTextContent('Coincide: nombre, país, edad, continuidad de temporadas')
    expect(section).not.toHaveTextContent(/continuity|country/)
  })

  it('lists the players of ACB too: the exporter publishes them (#1413)', async () => {
    serve({ acb: { items: [player({ external: 'acb:7', name: 'Mario Ruiz', birth: '2001-02-03', method: 'birth+name', candidates: [person({ shared: ['RUIZ'] })] })] } })
    open()
    const section = (await screen.findByRole('heading', { level: 2, name: 'ACB: 1 jugador por revisar' })).closest('section')!
    expect(section).toHaveTextContent('La regla automática compara la fecha de nacimiento y el nombre.')
    expect(section).toHaveTextContent('Coincide: RUIZ')
  })

  it('the players are in the order of their names, so two who share a candidate because they are called the same are together', async () => {
    serve({ fbcyl: { items: ['ÓSCAR GIL', 'ZOE RUIZ', 'ANA LÓPEZ', 'ANA LÓPEZ'].map((name, i) => player({ external: `fbcyl:${i}`, name })) } })
    open()
    await screen.findByRole('heading', { level: 2 })
    expect(screen.getAllByRole('heading', { level: 3 }).map(h => h.textContent)).toEqual(['ANA LÓPEZ', 'ANA LÓPEZ', 'ÓSCAR GIL', 'ZOE RUIZ'])
  })

  it('of a long career it shows the latest three and says how many more the profile has', async () => {
    const trail = [2025, 2024, 2023, 2022, 2021].map(y => ({ season: `${y}/${y + 1}`, team: `CB ${y}`, competition: 'L.F.-2' }))
    serve({ fbcyl: { items: [player({ candidates: [person({ trail })] })] } })
    open()
    const row = candidate(await caseOf('ANA LÓPEZ'), 'ANA LOPEZ DIAZ')
    expect(row).toHaveTextContent('CB 2023')
    expect(row).not.toHaveTextContent('CB 2022')
    expect(row).toHaveTextContent('y 2 más en su ficha')
  })

  it('a publication from before #1401 (it says neither where they played nor whether they have a profile) is still read: the club, and no link', async () => {
    serve({ fbcyl: { items: [player({ clubs: ['CB ALFA', 'CB BETA'], trail: undefined, candidates: [person({ trail: undefined, birth: '2004-05-06' }), person({ feb: 'feb:102', name: null, trail: undefined })] })] } })
    open()
    const row = await caseOf('ANA LÓPEZ')
    expect(within(row).getByText('CB ALFA · CB BETA')).toBeInTheDocument()
    expect(candidate(row, 'ANA LOPEZ DIAZ')).toHaveTextContent('Nacimiento: 2004-05-06')
    expect(within(row).getByText('feb:102')).toBeInTheDocument()                                    // nobody knows the name: the number is what there is
    expect(within(row).queryByRole('link')).not.toBeInTheDocument()
  })

  it('without a session it offers no button to decide or to propose (the reading is open, the writing needs an account)', async () => {
    open()
    await screen.findByRole('heading', { name: /FBCYL/ })
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
    expect(screen.queryByRole('checkbox')).not.toBeInTheDocument()
  })

  it('a queue that goes away while the page is open says there is nothing to review, it does not fail (regression)', async () => {
    const review = 'review.gone.json'
    const withReview = JSON.stringify({ ...JSON.parse(readTalent('index.json')), review: { file: review, bytes: 1, sha256: 'x', wraps: [] } })
    // the publication moves on the moment the queue file is asked for: the manifest it serves after that has no queue
    Object.defineProperty(host.override, 'index.json', { get: () => (host.requested.includes(review) ? withoutQueue() : withReview), enumerable: true, configurable: true })
    host.override[review] = null
    open()
    // the queue is asked for twice (the publication moved on): the second read is the one that finds nothing
    expect(await screen.findByText('No hay enlaces pendientes de revisión.', {}, { timeout: 5000 })).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})
