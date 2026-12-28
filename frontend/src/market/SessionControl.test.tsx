import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { rehearseClosing } from './data'
import SessionControl, { AccessNotice } from './SessionControl'

const reply = (status: number, body?: unknown, type = 'application/json') => () => Promise.resolve(new Response(body === undefined ? null : typeof body === 'string' ? body : JSON.stringify(body), { status, headers: { 'content-type': type } }))
const serve = (session: () => Promise<Response>, logout = () => Promise.resolve(Response.json({ ok: true }))) => {
  const calls: Array<[string, string]> = []
  vi.stubGlobal('fetch', vi.fn((url: string, init?: RequestInit) => {
    calls.push([init?.method ?? 'GET', url])
    return url === '/api/talent/logout' ? logout() : session()
  }))
  return calls
}
const show = (ui = <SessionControl go={() => undefined} />, path = '/') => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter></QueryClientProvider>)
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); rehearseClosing(false) })

describe('the session control of Talent (#988)', () => {
  it.each([
    ['the routes do not exist (404)', reply(404, 'Not found', 'text/plain')],
    ['the host answers the page of the app (200 HTML: a preview with no functions)', reply(200, '<!doctype html><html></html>', 'text/html')],
    ['the network fails', () => Promise.reject(new Error('offline'))],
  ])('draws nothing when %s: the reading is open and nothing changes for anyone', async (_name, session) => {
    serve(session)
    const { container } = show()
    await waitFor(() => expect(fetch).toHaveBeenCalled())
    await new Promise(resolve => setTimeout(resolve, 20))
    expect(container).toBeEmptyDOMElement()
  })

  it('without a session it offers «Entrar», which goes to the login of the server', async () => {
    serve(reply(401, { error: 'no_session' }))
    const go = vi.fn()
    show(<SessionControl go={go} />)
    await userEvent.click(await screen.findByRole('button', { name: 'Entrar' }))
    expect(go).toHaveBeenCalledWith('/api/talent/login')
  })

  it('with a session it says the club and the role, and «Salir» closes it and loads the page again: the key of the club and what it opened go with the page (#1375)', async () => {
    const calls = serve(reply(200, { personId: 'p', clubId: 'c', clubName: 'Club A', role: 'analista', projectAdmin: false }))
    const go = vi.fn(() => { expect(calls).toContainEqual(['POST', '/api/talent/logout']) })                    // first the session is closed
    show(<SessionControl go={go} />)
    expect(await screen.findByText('Club A · Analista')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Salir' }))
    await waitFor(() => expect(go).toHaveBeenCalledWith('/'))
  })

  it('«Salir» says it is working and does not wait for ever for a server that does not answer: what the page has in memory must go anyway', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    serve(reply(200, { personId: 'p', clubId: 'c', clubName: 'Club A', role: 'lector', projectAdmin: false }), () => new Promise(() => undefined))
    const go = vi.fn()
    show(<SessionControl go={go} />)
    const leave = await screen.findByRole('button', { name: 'Salir' })
    await userEvent.setup({ advanceTimers: vi.advanceTimersByTime }).click(leave)
    expect(leave).toBeDisabled()
    expect(go).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(5000)
    expect(go).toHaveBeenCalledWith('/')
  })

  it('the administrator of the project has no club and says so; a person with no club left is told they have no access', async () => {
    serve(reply(200, { personId: 'p', clubId: null, clubName: null, role: null, projectAdmin: true }))
    const first = show()
    expect(await screen.findByText('Administrador del proyecto')).toBeInTheDocument()
    first.unmount()
    serve(reply(403, { error: 'forbidden' }))
    show()
    expect(await screen.findByText('Sin acceso')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Salir' })).toBeInTheDocument()
  })

  it('the notice of a denied login explains it and is not shown otherwise', () => {
    show(<AccessNotice />, '/?acceso=denegado')
    expect(screen.getByRole('status')).toHaveTextContent(/no tiene acceso.*invite a ese correo.*7 días/i)          // nobody receives an invitation: there is no email (#1395)
    document.body.innerHTML = ''
    show(<AccessNotice />, '/')
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })

  it('the rehearsal of the closing (#1376) says what the page is read with while it lasts, whatever its address is, and does not hide a denied login', () => {
    rehearseClosing()
    const first = show(<AccessNotice />, '/mi-equipo')
    expect(screen.getByRole('status')).toHaveTextContent(/ensayo.*clave de tu club/i)
    first.unmount()
    show(<AccessNotice />, '/?acceso=denegado')
    expect(screen.getAllByRole('status').map(n => /ensayo/i.test(n.textContent ?? '') ? 'ensayo' : 'denegado').sort()).toEqual(['denegado', 'ensayo'])
  })
})
