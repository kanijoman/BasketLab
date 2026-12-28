import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import ClubsPage from './ClubsPage'
import { staffBrowser, type StaffBrowser } from '@/test/staffBrowser'
import { makeWorld, type World } from '@/test/talentWorld'

/** The administrator of the project gives a club its access (#1395), against the REAL routes of the server and their database (in memory). */
const DAY = 24 * 3600
const owner = { sub: 'g-owner', email: 'owner@basketlab.es', name: 'Owner', hd: 'basketlab.es' }
const ana = { sub: 'g-ana', email: 'ana@gmail.com', name: 'Ana' }

let w: World
let browser: StaffBrowser
let copied: string[]
beforeEach(async () => {
  w = await makeWorld()
  browser = staffBrowser(w)
  browser.cookie = (await w.signIn(owner)).cookie ?? ''
  copied = []
  Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: async (text: string) => { copied.push(text) } } })
})
afterEach(() => { vi.restoreAllMocks() })

const open = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter><ClubsPage /></MemoryRouter></QueryClientProvider>)
const press = (name: string | RegExp, within_: HTMLElement = document.body) => userEvent.click(within(within_).getByRole('button', { name }))
const clubOf = async (name: string) => (await screen.findByRole('heading', { level: 3, name })).closest('li')!
const add = async (name: string, email: string) => {
  await userEvent.type(await screen.findByRole('textbox', { name: 'Nombre del club' }), name)
  await userEvent.type(screen.getByRole('textbox', { name: 'Correo de su primer administrador' }), email)
  await press('Dar de alta')
}

describe('the clubs with access to Talent (#1395)', () => {
  it('a new club appears with its administrator invited and the notice ready to copy: Talent sends no email, so whoever invites tells them', async () => {
    open()
    expect(await screen.findByText(/Todavía no hay ningún club/)).toBeInTheDocument()
    await add('Club A', 'Ana@gmail.com')
    const club = await clubOf('Club A')
    expect(club).toHaveTextContent(/ana@gmail\.com/)
    expect(club).toHaveTextContent(/Nadie dentro por ahora/)
    expect(screen.getByText(/Talent no envía ningún correo/)).toBeInTheDocument()
    expect(screen.getByText(/siguiente publicación/)).toBeInTheDocument()
    expect(screen.getByRole('textbox', { name: 'Nombre del club' })).toHaveValue('')
    const copy = within(club).getByRole('button', { name: 'Copiar el aviso para ana@gmail.com' })
    expect(copy).toHaveFocus()                                                                       // the next thing to do
    await userEvent.click(copy)
    expect(copied).toHaveLength(1)
    expect(copied[0]).toContain(window.location.origin)
    expect(copied[0]).toMatch(/Club A[\s\S]*antes del 22 de enero[\s\S]*ana@gmail\.com/)                // the clock of the world is on 15 January 2027
    expect(await within(club).findByText('Aviso copiado')).toBeInTheDocument()
    await w.signIn(ana)
    expect((await w.store.findPerson(ana.sub))?.membership?.role).toBe('admin')
  })

  it('a club that already exists is not repeated: it says so and what was written is still there', async () => {
    await w.store.createClub('Club A')
    open()
    await add('club a', 'ana@gmail.com')
    expect(await screen.findByRole('alert')).toHaveTextContent('Ya hay un club con ese nombre.')
    expect(screen.getByRole('textbox', { name: 'Correo de su primer administrador' })).toHaveValue('ana@gmail.com')
    expect(await w.store.listClubs()).toHaveLength(1)
  })

  it('a name of nothing but spaces is not blamed on the email (review of #1419)', async () => {
    open()
    await add('   ', 'ana@gmail.com')
    expect(await screen.findByRole('alert')).toHaveTextContent('Revisa el nombre del club y el correo: alguno no es válido.')
    expect(await w.store.listClubs()).toEqual([])
  })

  it('a club opened while the list was still being read is in it: what that reading says is from before (review of #1419)', async () => {
    let arrive: (late: Response) => void = () => {}
    let reads = 0
    browser.answer = (method, url) => (method === 'GET' && url.endsWith('/clubs') && reads++ === 0 ? new Promise(resolve => { arrive = resolve }) : null)
    open()
    await add('Club A', 'ana@gmail.com')
    const copy = await within(await clubOf('Club A')).findByRole('button', { name: 'Copiar el aviso para ana@gmail.com' })
    expect(copy).toHaveFocus()
    arrive(Response.json({ clubs: [] }))
    await new Promise(resolve => setTimeout(resolve, 30))
    expect(copy).toBeInTheDocument()
  })

  it('says of each club who can enter, and which one has nobody left', async () => {
    const a = await w.store.createClub('Club A')
    for (const [who, role] of [[ana, 'admin'], [{ sub: 'g-bea', email: 'bea@gmail.com' }, 'lector']] as const) {
      await w.store.invite(a.id, who.email, role, w.clock.now)
      await w.signIn(who)
    }
    await w.store.createClub('Club B')
    open()
    expect(await clubOf('Club A')).toHaveTextContent('2 personas, 1 administra el club')
    expect(await clubOf('Club B')).toHaveTextContent(/Nadie dentro ni invitado\s*Sin acceso/)
    expect((await screen.findAllByRole('heading', { level: 3 })).map(h => h.textContent)).toEqual(['Club A', 'Club B'])
  })

  it('an invitation that expired says so and is renewed in its place; one to the wrong email is withdrawn, and the club is left with no access', async () => {
    const club = await w.store.createClub('Club A')
    await w.store.invite(club.id, 'ana@gmail.com', 'admin', w.clock.now - 7 * DAY)
    open()
    const row = await clubOf('Club A')
    expect(row).toHaveTextContent(/Caducada/)
    expect(within(row).queryByRole('button', { name: /Copiar/ })).not.toBeInTheDocument()               // telling them would be of no use
    await press('Invitar de nuevo a ana@gmail.com', row)
    expect(await within(row).findByRole('button', { name: 'Copiar el aviso para ana@gmail.com' })).toHaveFocus()
    expect(row).not.toHaveTextContent(/Caducada/)
    await press('Retirar la invitación de ana@gmail.com', row)
    await waitFor(() => expect(row).toHaveTextContent(/Sin acceso/))
    expect(row).not.toHaveTextContent(/ana@gmail\.com/)
    expect((await w.signIn(ana)).cookie).toBeNull()
  })

  it('invites another administrator to a club that is there', async () => {
    const club = await w.store.createClub('Club A')
    open()
    const row = await clubOf('Club A')
    await press('Invitar a un administrador de Club A', row)
    const email = within(row).getByRole('textbox', { name: 'Correo del administrador' })
    expect(email).toHaveFocus()
    await userEvent.type(email, 'ana@gmail.com{Enter}')
    expect(await within(row).findByRole('button', { name: 'Copiar el aviso para ana@gmail.com' })).toHaveFocus()
    expect(await w.store.listInvitations(club.id, w.clock.now)).toMatchObject([{ email: 'ana@gmail.com', role: 'admin' }])
  })

  it('when the browser does not let it copy, the notice is there to be copied by hand', async () => {
    Object.defineProperty(navigator, 'clipboard', { configurable: true, value: undefined })
    open()
    await add('Club A', 'ana@gmail.com')
    const club = await clubOf('Club A')
    await press('Copiar el aviso para ana@gmail.com', club)
    expect(await within(club).findByText(/No se ha podido copiar/)).toBeInTheDocument()
    expect(within(club).getByText(/elige tu cuenta de Google ana@gmail\.com/)).toBeInTheDocument()
  })

  it('what cannot be saved is said and nothing is lost; a list that cannot be read can be asked for again', async () => {
    let down = true
    browser.answer = (method, url) => (down && url.includes('/clubs') ? Response.json({}, { status: method === 'GET' ? 500 : 503 }) : null)
    open()
    expect(await screen.findByText(/No se han podido cargar los clubes/)).toBeInTheDocument()
    await add('Club A', 'ana@gmail.com')
    expect(await screen.findByText('No se ha podido guardar. Prueba de nuevo.')).toBeInTheDocument()
    down = false
    await press('Reintentar')
    expect(await screen.findByText(/Todavía no hay ningún club/)).toBeInTheDocument()
    await press('Dar de alta')                                                                       // what was written was not lost
    expect(await clubOf('Club A')).toBeInTheDocument()
  })
})

describe('who the page of the clubs is for (#1395)', () => {
  it.each([
    ['the administrator of a club', async () => { await w.store.invite((await w.store.createClub('Club A')).id, ana.email, 'admin', w.clock.now); return (await w.signIn(ana)).cookie ?? '' }, /Solo para quien administra el proyecto/],
    ['nobody signed in', async () => '', /Solo para quien administra el proyecto/],
  ])('%s sees who it is for and asks the server for nothing', async (_who, cookie, words) => {
    browser.cookie = await cookie()
    const asked: string[] = []
    browser.answer = (_method, url) => { asked.push(url); return null }
    open()
    expect(await screen.findByText(words)).toBeInTheDocument()
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
    expect(asked).toEqual(['/api/talent/session'])
  })
})
