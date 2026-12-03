import { render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it } from 'vitest'
import MarketApp from './MarketApp'
import DataFreshnessNotice from './DataFreshnessNotice'
import { loadTalentFreshness, resetTalentData, setTalentBase } from './data'
import { readTalent, serveTalentData, TALENT_BASE } from '@/test/talentDataHost'
import type { WebDataHost } from '@/test/webDataHost'

// #1251: Talent says how fresh the archive it publishes from is, under the header, when it is not: the last refresh failed or the last good one is more than a day and a half old.
let host: WebDataHost
const NOW = Date.parse('2026-12-03T12:00:00Z')
const FEB = { source: 'feb', state: 'failed', ok: false, last_ok: '2026-12-01T10:12:05Z', finished: '2026-12-02T12:21:49Z' }
const withSources = (sources: unknown) => { host.override['index.json'] = JSON.stringify({ ...JSON.parse(readTalent('index.json')), sources }) }
beforeEach(() => { localStorage.clear(); resetTalentData(); setTalentBase(TALENT_BASE); host = serveTalentData() })

const qc = () => new QueryClient({ defaultOptions: { queries: { retry: false } } })
const notice = (now = NOW) => render(<QueryClientProvider client={qc()}><DataFreshnessNotice now={now} /></QueryClientProvider>)

describe('what the manifest says of the freshness', () => {
  it('is the list of its sources, and nothing for a publication from before it', async () => {
    expect(await loadTalentFreshness()).toEqual([])
    resetTalentData()
    withSources([FEB, { ...FEB, source: 'fbcyl' }])
    expect((await loadTalentFreshness()).map(s => s.source)).toEqual(['feb', 'fbcyl'])
  })

  it('is nothing, and breaks nothing, when the publication cannot be had', async () => {
    host.override['index.json'] = null
    expect(await loadTalentFreshness()).toEqual([])
  })
})

describe('the notice', () => {
  it('says the date of the data and that the refresh failed, once for FEB and FBCYL together', async () => {
    withSources([FEB, { ...FEB, source: 'fbcyl' }])
    notice()
    expect(await screen.findByRole('status')).toHaveTextContent('Datos de FEB y FBCYL del 01/12: la última actualización falló.')
  })

  it('says nothing when the archive is fresh', async () => {
    withSources([{ ...FEB, state: 'ok', ok: true, last_ok: '2026-12-03T07:00:00Z' }])
    notice()
    await waitFor(() => expect(host.requested).toContain('index.json'))
    await new Promise(resolve => setTimeout(resolve, 20))
    expect(screen.queryByRole('status')).toBeNull()
  })

  it('says nothing without freshness in the manifest', async () => {
    notice()
    await waitFor(() => expect(host.requested).toContain('index.json'))
    await new Promise(resolve => setTimeout(resolve, 20))
    expect(screen.queryByRole('status')).toBeNull()
  })

  it('is under the header of Talent, above the page', async () => {
    withSources([FEB])
    render(<QueryClientProvider client={qc()}><MemoryRouter initialEntries={['/']}><MarketApp /></MemoryRouter></QueryClientProvider>)
    const status = await screen.findByText(/Datos de FEB del \d\d\/\d\d: la última actualización falló\./)
    expect(status.compareDocumentPosition(await screen.findByRole('heading', { level: 1, name: /Buscador de jugadores/ })) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })
})
