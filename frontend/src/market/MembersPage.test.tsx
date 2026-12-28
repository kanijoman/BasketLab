import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import MembersPage from './MembersPage'
import { staffBrowser, type StaffBrowser } from '@/test/staffBrowser'
import { makeWorld, type World } from '@/test/talentWorld'

/** The administrator of a club and who enters Talent with it (#1395), against the REAL routes of the server and their database (in memory). */
const DAY = 24 * 3600
const ana = { sub: 'g-ana', email: 'ana@gmail.com', name: 'Ana López' }
const bea = { sub: 'g-bea', email: 'bea@gmail.com', name: 'Bea Ruiz' }

let w: World
let browser: StaffBrowser
let clubId: string
let copied: string[]
const joins = async (who: typeof ana, role: 'lector' | 'analista' | 'admin') => { await w.store.invite(clubId, who.email, role, w.clock.now); return (await w.signIn(who)).cookie ?? '' }
beforeEach(async () => {
  w = await makeWorld()
  browser = staffBrowser(w)
  clubId = (await w.store.createClub('Club A')).id
  browser.cookie = await joins(ana, 'admin')
  copied = []
  Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: async (text: string) => { copied.push(text) } } })
})
afterEach(() => { vi.restoreAllMocks() })

const open = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter><MembersPage /></MemoryRouter></QueryClientProvider>)
const rowOf = async (text: string) => (await screen.findByText(text)).closest('li')!
/** Presses a button once it can be: while something is being saved the others wait. */
const press = async (name: string | RegExp, el: HTMLElement = document.body) => {
  const button = await within(el).findByRole('button', { name })
  await waitFor(() => expect(button).toBeEnabled())
  await userEvent.click(button)
}
const invite = async (email: string, role?: string) => {
  await userEvent.type(await screen.findByRole('textbox', { name: 'Correo' }), email)
  if (role) await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Rol' }), role)
  await press('Invitar')
}
const roleOf = async (sub: string) => (await w.store.findPerson(sub))?.membership?.role

describe('the people of a club (#1395)', () => {
  it('says who enters with the club, and offers nothing on oneself: the club would be left without anybody to administer it', async () => {
    await joins(bea, 'lector')
    open()
    const [me, other] = [await rowOf('Ana López'), await rowOf('Bea Ruiz')]
    expect(me).toHaveTextContent(/ana@gmail\.com.*Administrador.*tú/)
    expect([within(me).queryAllByRole('button'), within(me).queryAllByRole('combobox')]).toEqual([[], []])
    expect(within(other).getByRole('combobox', { name: 'Rol de Bea Ruiz' })).toHaveValue('lector')
  })

  it('invites with a role: the invitation appears with until when it lasts and the notice to copy, because Talent sends no email', async () => {
    open()
    await invite('Bea@gmail.com', 'Analista')
    const row = await rowOf('bea@gmail.com')
    expect(row).toHaveTextContent(/Analista/)
    expect(row).toHaveTextContent(/antes del 22 de enero/)
    expect(screen.getByText(/Talent no envía ningún correo/)).toBeInTheDocument()
    const copy = within(row).getByRole('button', { name: 'Copiar el aviso para bea@gmail.com' })
    expect(copy).toHaveFocus()
    await userEvent.click(copy)
    expect(copied[0]).toMatch(/Club A[\s\S]*bea@gmail\.com/)
    expect(screen.getByRole('textbox', { name: 'Correo' })).toHaveValue('')
    await w.signIn(bea)
    expect(await roleOf(bea.sub)).toBe('analista')
  })

  it('changes the role of a person at once', async () => {
    await joins(bea, 'lector')
    open()
    const role = within(await rowOf('Bea Ruiz')).getByRole('combobox', { name: 'Rol de Bea Ruiz' })
    await userEvent.selectOptions(role, 'Analista')
    await waitFor(async () => expect(await roleOf(bea.sub)).toBe('analista'))
    await waitFor(() => expect(role).toHaveValue('analista'))
    expect(browser.writes).toEqual(['PATCH'])
  })

  it('a role that could not be saved goes back to the one the person has, and it says so', async () => {
    await joins(bea, 'lector')
    browser.answer = method => (method === 'PATCH' ? Response.json({}, { status: 500 }) : null)
    open()
    const role = within(await rowOf('Bea Ruiz')).getByRole('combobox', { name: 'Rol de Bea Ruiz' })
    await userEvent.selectOptions(role, 'Analista')
    expect(await screen.findByRole('alert')).toHaveTextContent('No se ha podido guardar. Prueba de nuevo.')
    await waitFor(() => expect(role).toHaveValue('lector'))
  })

  it('asks before removing somebody, and the keyboard falls on «Cancelar»; once confirmed she has no access from her next request', async () => {
    const hers = await joins(bea, 'lector')
    open()
    const row = await rowOf('Bea Ruiz')
    await press('Quitar a Bea Ruiz', row)
    expect(within(row).getByRole('button', { name: 'Cancelar' })).toHaveFocus()
    await press('Cancelar', row)
    expect(within(row).getByRole('button', { name: 'Quitar a Bea Ruiz' })).toHaveFocus()
    expect(browser.writes).toEqual([])
    await press('Quitar a Bea Ruiz', row)
    await press('Sí, quitar', row)
    await waitFor(() => expect(screen.queryByText('Bea Ruiz')).not.toBeInTheDocument())
    expect(screen.getByRole('status')).toHaveTextContent('Bea Ruiz ya no tiene acceso.')
    expect(screen.getByRole('heading', { level: 2, name: 'Personas con acceso' })).toHaveFocus()       // her row is gone: the keyboard goes on from the list, not from the top of the page
    expect((await w.call('GET', '/api/talent/session', { cookie: hers })).status).toBe(403)
  })

  it('a double click on «Quitar» does not confirm: «Sí, quitar» appears under the pointer and the second click is not for it', async () => {
    await joins(bea, 'lector')
    open()
    const row = await rowOf('Bea Ruiz')
    await userEvent.dblClick(within(row).getByRole('button', { name: 'Quitar a Bea Ruiz' }))
    const yes = within(row).getByRole('button', { name: 'Sí, quitar' })
    fireEvent.click(yes, { detail: 2 })
    await new Promise(resolve => setTimeout(resolve, 30))
    expect(browser.writes).toEqual([])
    expect(await roleOf(bea.sub)).toBe('lector')
  })

  it.each([
    ['somebody who is already in the club', 'ANA@gmail.com', null, 'Esa persona ya está en el club.'],
    ['an address the server does not accept', 'bea@gmail', null, 'Revisa el correo: no parece una dirección válida.'],
    ['too many in an hour', 'bea@gmail.com', 429, 'Demasiadas invitaciones seguidas. Prueba de nuevo dentro de una hora.'],
    ['a session that has ended', 'bea@gmail.com', 401, 'Tu sesión ha caducado. Vuelve a entrar para seguir.'],
  ])('says why it cannot invite: %s', async (_name, email, status, words) => {
    browser.answer = method => (status && method === 'POST' ? Response.json({}, { status }) : null)
    open()
    await invite(email)
    expect(await screen.findByRole('alert')).toHaveTextContent(words)
    expect(screen.getByRole('textbox', { name: 'Correo' })).toHaveValue(email)
    expect(await w.store.listInvitations(clubId, w.clock.now)).toEqual([])
  })

  it('an invitation that expired is renewed with the role it had; one that is not wanted any more is withdrawn', async () => {
    await w.store.invite(clubId, 'bea@gmail.com', 'analista', w.clock.now - 7 * DAY)
    open()
    const row = await rowOf('bea@gmail.com')
    expect(row).toHaveTextContent(/Caducada/)
    await press('Invitar de nuevo a bea@gmail.com', row)
    await screen.findByRole('button', { name: 'Copiar el aviso para bea@gmail.com' })               // the new one is on the page: the row of the old one is not it
    expect(await w.store.listInvitations(clubId, w.clock.now)).toMatchObject([{ email: 'bea@gmail.com', role: 'analista', expired: false }])
    await press('Retirar la invitación de bea@gmail.com')
    await waitFor(() => expect(screen.queryByText('bea@gmail.com')).not.toBeInTheDocument())
    expect((await w.signIn(bea)).cookie).toBeNull()
  })

  it('what somebody else did meanwhile is said, and the list is read again; if it cannot be read, nothing says that it is right (review of #1419)', async () => {
    await w.store.invite(clubId, 'bea@gmail.com', 'lector', w.clock.now)
    open()
    const row = await rowOf('bea@gmail.com')
    await w.signIn(bea)                                                                              // she comes in while the page is open
    browser.answer = (method, url) => (method === 'GET' && url.endsWith('/members') ? Response.json({}, { status: 500 }) : null)
    await press('Retirar la invitación de bea@gmail.com', row)
    await waitFor(() => expect(screen.getAllByRole('alert').map(alert => alert.textContent)).toEqual(['Eso ya había cambiado. Revisa la lista.', expect.stringMatching(/^No se ha podido cargar quién tiene acceso/)]))
    browser.answer = () => null
    await press('Reintentar')
    expect(await rowOf('Bea Ruiz')).toBeInTheDocument()
    expect(screen.queryByText('bea@gmail.com', { selector: 'span' })).not.toBeInTheDocument()          // the invitation, which is what she used
  })

  it('a list that cannot be read is said and can be asked for again, and meanwhile nobody is missing from it by mistake', async () => {
    let down = true
    browser.answer = (_method, url) => (down && url.endsWith('/members') ? Response.json({}, { status: 500 }) : null)
    open()
    expect(await screen.findByText(/No se ha podido cargar quién tiene acceso/)).toBeInTheDocument()
    expect(screen.queryByRole('heading', { level: 2, name: 'Personas con acceso' })).not.toBeInTheDocument()
    down = false
    await press('Reintentar')
    expect(await screen.findByText('Ana López')).toBeInTheDocument()
  })
})

describe('who the page of the people is for (#1395)', () => {
  const sees = async (words: RegExp) => {
    open()
    expect(await screen.findByText(words)).toBeInTheDocument()
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
  }
  it.each(['lector', 'analista'] as const)('a %s is told who does it, with no button to sign in again', async role => {
    browser.cookie = await joins(bea, role)
    await sees(/Solo para quien administra un club/)
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('who has not signed in can do it from there', async () => {
    browser.cookie = ''
    await sees(/Solo para quien administra un club/)
    expect(screen.getByRole('button', { name: 'Entrar con Google' })).toBeInTheDocument()
  })

  it('where there is no server of accounts it says that, and not that the account is wrong', async () => {
    browser.answer = () => new Response('<!doctype html>', { headers: { 'content-type': 'text/html' } })
    await sees(/no está disponible/)
  })
})
