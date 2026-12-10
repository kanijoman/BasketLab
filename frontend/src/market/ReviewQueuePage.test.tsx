import { render, screen, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as data from './data'
import { resetTalentData, setTalentBase } from './data'
import ReviewQueuePage from './ReviewQueuePage'
import type { ReviewQueueDocument } from './reviewQueue'
import { serveTalentData, TALENT_BASE } from '@/test/talentDataHost'

/** The queue of the staff (#980), read-only: the publication of `talent-data` has it under `review` (a publication without one has no queue). */
beforeEach(() => { localStorage.clear(); sessionStorage.clear(); resetTalentData(); setTalentBase(TALENT_BASE); serveTalentData() })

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

  it('is read-only: it decides nothing, so it offers no button to confirm or to reject a link', async () => {
    vi.spyOn(data, 'loadReviewQueue').mockResolvedValue(queue)
    open()
    await screen.findByRole('heading', { name: /FBCYL/ })
    expect(screen.queryByRole('button', { name: /confirmar|rechazar|enlazar|aceptar/i })).not.toBeInTheDocument()
  })
})
