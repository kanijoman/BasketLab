import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import AccessGate from './AccessGate'
import MarketApp from './MarketApp'
import { loadCompetitionRows, loadTalentCompetitions, resetTalentData, setTalentBase } from './data'
import { forgetStaffKey, StaffAccessError } from './staffKey'
import { closedManifest, keyOf, LF2_KEY, readTalent, refusal, resealedManifest, serveStaffKey, serveTalentData, TALENT_BASE } from '@/test/talentDataHost'
import type { WebDataHost } from '@/test/webDataHost'

/** What Talent shows in the place of its pages to who cannot open the data (#1375): why, and what to do about it. */
let host: WebDataHost
beforeEach(() => { localStorage.clear(); resetTalentData(); forgetStaffKey(); setTalentBase(TALENT_BASE); host = serveTalentData() })
const close = () => { host.override['index.json'] = closedManifest() }
/** The publication is replaced during the visit: the manifest is `manifest` and the file of LF2 that the page knows has gone. */
const replace = async (manifest: string) => {
  const { file } = (await loadTalentCompetitions()).find(c => c.key === LF2_KEY)!
  const next = JSON.parse(manifest) as { competitions: Array<{ key: string; file: string }> }
  next.competitions.find(c => c.key === LF2_KEY)!.file = 'players/sealed-again.json'
  host.override = { 'index.json': JSON.stringify(next), [file]: null, 'players/sealed-again.json': readTalent(file) }
}
const inApp = (ui: React.ReactElement) => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter>{ui}</MemoryRouter></QueryClientProvider>)
const gate = (go = vi.fn()) => { inApp(<AccessGate go={go}><p>las páginas</p></AccessGate>); return go }

describe('the access to Talent (#1375)', () => {
  it('while the data is open the pages are there from the first moment and nobody has to sign in', async () => {
    const asked = serveStaffKey(refusal(401))
    gate()
    expect(screen.getByText('las páginas')).toBeInTheDocument()
    await new Promise(resolve => setTimeout(resolve, 20))
    expect(screen.getByText('las páginas')).toBeInTheDocument()
    expect(asked).not.toHaveBeenCalled()
  })

  it('without a session it asks to sign in with Google, which goes to the login of the server', async () => {
    close()
    serveStaffKey(refusal(401))
    const go = gate()
    await userEvent.click(await screen.findByRole('button', { name: 'Entrar con Google' }))
    expect(go).toHaveBeenCalledWith('/api/talent/login')
    expect(screen.queryByText('las páginas')).not.toBeInTheDocument()
  })

  it.each([
    ['an account with no club is told to ask for an invitation, which is not an email they receive (#1395)', refusal(403), /no pertenece a ningún club.*que invite a ese correo/],
    ['a club that is not in the publication yet is told when it will be', () => keyOf('club:new'), /siguiente publicación/],
  ])('%s, and has no button that does nothing', async (_name, answer, words) => {
    close()
    serveStaffKey(answer)
    gate()
    expect(await screen.findByText(words)).toBeInTheDocument()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('when the server does not answer it can be tried again, and then the pages come back', async () => {
    close()
    let up = false
    serveStaffKey(() => (up ? keyOf() : refusal(500)()))
    gate()
    const again = await screen.findByRole('button', { name: 'Reintentar' })
    up = true
    await userEvent.click(again)
    expect(await screen.findByText('las páginas')).toBeInTheDocument()
  })

  it('trying again reads the publication again too: the wrong key may have been the one of the data', async () => {
    host.override['index.json'] = await resealedManifest('another-master-key-the-server-does-not-have')
    serveStaffKey(() => keyOf())
    gate()
    const again = await screen.findByRole('button', { name: 'Reintentar' })
    close()
    await userEvent.click(again)
    expect(await screen.findByText('las páginas')).toBeInTheDocument()
  })

  it('a publication that is closed during the visit shows the door when a page needs a file that has gone', async () => {
    serveStaffKey(refusal(401))
    gate()
    await replace(closedManifest())
    await expect(loadCompetitionRows(LF2_KEY)).rejects.toBeInstanceOf(StaffAccessError)
    expect(await screen.findByRole('button', { name: 'Entrar con Google' })).toBeInTheDocument()
    expect(screen.queryByText('las páginas')).not.toBeInTheDocument()
  })

  it('one that is replaced and is still open changes nothing: the page stays where it was and nobody is asked', async () => {
    const asked = serveStaffKey(refusal(401))
    gate()
    const page = screen.getByText('las páginas')
    await replace(readTalent('index.json'))
    expect((await loadCompetitionRows(LF2_KEY)).rows.length).toBeGreaterThan(0)
    await new Promise(resolve => setTimeout(resolve, 20))
    expect(page.isConnected).toBe(true)
    expect(asked).not.toHaveBeenCalled()
  })

  it('in the app it takes the place of the page, under the header; a member of a club sees the search', async () => {
    close()
    serveStaffKey(refusal(401))
    const first = inApp(<MarketApp />)
    expect(await screen.findByRole('heading', { level: 1, name: 'Acceso a Talent' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { level: 1, name: /Buscador de jugadores/ })).not.toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: 'Principal' })).toBeInTheDocument()
    first.unmount()
    resetTalentData()
    forgetStaffKey()
    serveStaffKey(() => keyOf())
    inApp(<MarketApp />)
    await waitFor(() => expect(screen.getAllByText(/ANA PRUEBA UNO/i).length).toBeGreaterThan(0))
    expect(screen.queryByText('Acceso a Talent')).not.toBeInTheDocument()
  })
})
