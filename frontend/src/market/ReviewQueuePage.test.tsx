import { render, screen, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as data from './data'
import { resetTalentData, setTalentBase } from './data'
import ReviewQueuePage from './ReviewQueuePage'
import type { ReviewQueueDocument } from './reviewQueue'
import { readTalent, serveTalentData, TALENT_BASE } from '@/test/talentDataHost'
import type { WebDataHost } from '@/test/webDataHost'

/** The queue of the staff (#980), read-only: the publication of `talent-data` has it under `review` (a publication without one has no queue). */
let host: WebDataHost
beforeEach(() => { localStorage.clear(); sessionStorage.clear(); resetTalentData(); setTalentBase(TALENT_BASE); host = serveTalentData() })
afterEach(() => { vi.restoreAllMocks() })          // a spied loader must not answer the next test

const open = () => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter><ReviewQueuePage /></MemoryRouter>
  </QueryClientProvider>,
)

const queue: ReviewQueueDocument = {
  format: 1,
  sources: {
    fbcyl: {
      items: [{
        external: 'fbcyl:uuid-1', name: 'MARTA RUIZ GIL', birth: null, clubs: ['CB ALFA', 'CB BETA'], method: 'name',
        candidates: [
          { feb: 'feb:101', name: 'M. RUIZ GIL', birth: '2004-05-06', team: 'CB ALFA', season: '2025', shared: ['CB ALFA'] },
          { feb: 'feb:102', name: null, birth: null, team: null, season: null, shared: [] },
        ],
      }],
    },
    fiba: {
      items: [{ external: 'fiba:9', name: 'ANA LÓPEZ', birth: '2004-05-06', clubs: [], method: 'birth+name', candidates: [{ feb: 'feb:7', name: 'ANA LOPEZ DIAZ', birth: '2004-05-06', team: 'CB GAMMA', season: '2024', shared: ['LOPEZ'] }] }],
    },
  },
}

describe('the review queue page (#980)', () => {
  it('says there is nothing to review when the publication has no queue, the real one of the exporter', async () => {
    open()
    expect(await screen.findByText('No hay enlaces pendientes de revisión.')).toBeInTheDocument()
  })

  it('lists each player waiting, with his candidates in FEB and the words they share, by source', async () => {
    vi.spyOn(data, 'loadReviewQueue').mockResolvedValue(queue)
    open()
    const fbcyl = (await screen.findByRole('heading', { name: /FBCYL/ })).closest('section')!
    const row = within(fbcyl).getByRole('row', { name: /MARTA RUIZ GIL/ })
    expect(within(row).getByText('Solo el nombre')).toBeInTheDocument()
    expect(within(row).getByText(/M\. RUIZ GIL/)).toBeInTheDocument()
    expect(within(row).getByText(/CB ALFA · 2025/)).toBeInTheDocument()
    expect(within(row).getByText(/en común: CB ALFA/)).toBeInTheDocument()
    expect(within(row).getByText(/feb:102/)).toBeInTheDocument()                 // a candidate without a published row keeps its id
    expect(within(row).getByText('sin palabras en común')).toBeInTheDocument()
    const fiba = screen.getByRole('heading', { name: /FIBA/ }).closest('section')!
    expect(within(fiba).getByRole('row', { name: /ANA LÓPEZ/ })).toHaveTextContent('Fecha de nacimiento y nombre')
  })

  it('lists the NCAA players too, with what the rule saw in Spanish and not the words of the code (#1338)', async () => {
    const ncaa = { items: [{ external: 'ncaa:7', name: 'Silvia Gonzalez', birth: null, clubs: [], method: 'name+origin+age',
      candidates: [{ feb: 'feb:2', name: 'SILVIA GONZALEZ NAVARRO', birth: '2005-02-09', team: 'CB ALFA', season: '2025', shared: ['name', 'country', 'age', 'continuity'] }] }] }
    vi.spyOn(data, 'loadReviewQueue').mockResolvedValue({ ...queue, sources: { ...queue.sources, ncaa } })
    open()
    const section = (await screen.findByRole('heading', { name: /NCAA/ })).closest('section')!
    const row = within(section).getByRole('row', { name: /Silvia Gonzalez/ })
    expect(row).toHaveTextContent('Nombre, país de origen y edad')
    expect(row).toHaveTextContent('en común: nombre, país, edad, continuidad de temporadas')
    expect(row).not.toHaveTextContent(/continuity|country/)
  })

  it('without a session it offers no button to confirm or to reject a link (the reading is open, the writing needs an account)', async () => {
    vi.spyOn(data, 'loadReviewQueue').mockResolvedValue(queue)
    open()
    await screen.findByRole('heading', { name: /FBCYL/ })
    expect(screen.queryByRole('button', { name: /confirmar|rechazar|enlazar|aceptar/i })).not.toBeInTheDocument()
  })

  it('a queue that goes away while the page is open says there is nothing to review, it does not fail (regression)', async () => {
    const manifest = JSON.parse(readTalent('index.json'))
    const review = 'review.gone.json'
    const withReview = JSON.stringify({ ...manifest, review: { file: review, bytes: 1, sha256: 'x', wraps: [] } })
    const without = JSON.stringify(manifest)
    // the publication moves on the moment the queue file is asked for: the manifest it serves after that has no queue
    Object.defineProperty(host.override, 'index.json', { get: () => (host.requested.includes(review) ? without : withReview), enumerable: true, configurable: true })
    host.override[review] = null
    open()
    // the queue is asked for twice (the publication moved on): the second read is the one that finds nothing
    expect(await screen.findByText('No hay enlaces pendientes de revisión.', {}, { timeout: 5000 })).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})

