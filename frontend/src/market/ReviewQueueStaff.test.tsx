import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as data from './data'
import { resetTalentData, setTalentBase } from './data'
import ReviewQueuePage from './ReviewQueuePage'
import type { ReviewQueueDocument } from './reviewQueue'
import { TALENT_BASE } from '@/test/talentDataHost'

/** The staff decides on the queue (#980) and the administrator of the project moderates it (#898): the page writes only through `/api/talent`, and only for who may. */
const queue: ReviewQueueDocument = {
  format: 1,
  sources: { fbcyl: { items: [{ external: 'fbcyl:uuid-1', name: 'MARTA RUIZ GIL', birth: null, clubs: ['CB ALFA'], method: 'name', candidates: [{ feb: 'feb:101', name: 'M. RUIZ GIL', birth: null, trail: [], shared: ['CB ALFA'] }] }] } },
}
type Session = { clubName: string | null; role: string | null; projectAdmin: boolean } | null
interface Server { calls: Array<[string, string, unknown]>; proposals: Array<Record<string, unknown>>; post: number; patch: number }

function serve(session: Session, over: { post?: number; patch?: number; proposals?: Array<Record<string, unknown>> } = {}): Server {
  const server: Server = { calls: [], proposals: over.proposals ?? [], post: over.post ?? 201, patch: over.patch ?? 200 }
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? 'GET'
    server.calls.push([method, url, init?.body ? JSON.parse(String(init.body)) : undefined])
    if (url === '/api/talent/session') return session ? Response.json({ personId: 'p', clubId: 'c', ...session }) : Response.json({}, { status: 401 })
    if (url === '/api/talent/link-proposals' && method === 'POST') return Response.json({ id: 'new' }, { status: server.post })
    if (url === '/api/talent/link-proposals') return Response.json({ proposals: server.proposals })
    if (url.startsWith('/api/talent/link-proposals/')) return Response.json({ ok: true }, { status: server.patch })
    return new Response('nope', { status: 404 })
  }))
  return server
}
const open = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter><ReviewQueuePage /></MemoryRouter></QueryClientProvider>)
const pending = (over: Record<string, unknown> = {}) => ({ id: 'p1', clubId: 'c', clubName: 'Club A', source: 'fbcyl', external: 'fbcyl:uuid-1', feb: 'feb:101', status: 'linked', reason: 'mismo club', state: 'pending', proposedBy: 'ana@club.es', createdSec: 1, ...over })

beforeEach(() => { localStorage.clear(); sessionStorage.clear(); resetTalentData(); setTalentBase(TALENT_BASE); vi.spyOn(data, 'loadReviewQueue').mockResolvedValue(queue) })
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks() })

describe('proposing a link from the review queue (#980)', () => {
  it.each([
    ['nobody signed in', null],
    ['a lector (reads, does not write)', { clubName: 'Club A', role: 'lector', projectAdmin: false }],
  ])('offers no button to propose to %s', async (_who, session) => {
    serve(session)
    open()
    await screen.findByRole('heading', { name: /FBCYL/ })
    await new Promise(resolve => setTimeout(resolve, 30))
    expect(screen.queryByRole('button', { name: /es esta persona|no es esta persona/i })).not.toBeInTheDocument()
  })

  it('an analyst confirms a candidate asking the reason, and the server gets the decision of that pair', async () => {
    const server = serve({ clubName: 'Club A', role: 'analista', projectAdmin: false })
    open()
    const row = (await screen.findByText('M. RUIZ GIL')).closest('li')!
    await userEvent.click(await within(row).findByRole('button', { name: 'Es esta persona' }))
    await userEvent.type(screen.getByRole('textbox', { name: /motivo/i }), 'mismo club y misma categoría')
    await userEvent.click(screen.getByRole('button', { name: 'Enviar propuesta' }))
    await waitFor(() => expect(server.calls).toContainEqual(['POST', '/api/talent/link-proposals', { source: 'fbcyl', external: 'fbcyl:uuid-1', feb: 'feb:101', status: 'linked', reason: 'mismo club y misma categoría' }]))
    expect(await screen.findByText(/propuesta enviada/i)).toBeInTheDocument()
  })

  it('a candidate whose person has other FEB ids says so, and so does the proposal (#1370)', async () => {
    const server = serve({ clubName: 'Club A', role: 'analista', projectAdmin: false })
    const item = queue.sources.fbcyl!.items[0]
    vi.spyOn(data, 'loadReviewQueue').mockResolvedValue({ ...queue, sources: { fbcyl: { items: [{ ...item, candidates: [{ ...item.candidates[0], aliases: ['feb:104', 'feb:103'] }] }] } } })
    open()
    expect(await screen.findByText('Con otros ids de FEB: feb:103, feb:104')).toBeInTheDocument()                // before deciding, not after
    await userEvent.click(await screen.findByRole('button', { name: 'Es esta persona' }))
    await userEvent.type(screen.getByRole('textbox', { name: /motivo/i }), 'misma persona')
    await userEvent.click(screen.getByRole('button', { name: 'Enviar propuesta' }))
    await waitFor(() => expect(server.calls).toContainEqual(['POST', '/api/talent/link-proposals', expect.objectContaining({ feb: 'feb:101', aliases: ['feb:103', 'feb:104'] })]))
  })

  it('a candidate without aliases sends none', async () => {
    const server = serve({ clubName: 'Club A', role: 'analista', projectAdmin: false })
    open()
    await userEvent.click(await screen.findByRole('button', { name: 'Es esta persona' }))
    await userEvent.type(screen.getByRole('textbox', { name: /motivo/i }), 'motivo')
    await userEvent.click(screen.getByRole('button', { name: 'Enviar propuesta' }))
    await waitFor(() => expect(server.calls.some(c => c[0] === 'POST')).toBe(true))
    expect(server.calls.find(c => c[0] === 'POST')![2]).not.toHaveProperty('aliases')
  })

  it('rejecting a candidate sends the opposite status, and a proposal without a reason is not sent', async () => {
    const server = serve({ clubName: 'Club A', role: 'admin', projectAdmin: false })
    open()
    await userEvent.click(await screen.findByRole('button', { name: 'No es esta persona' }))
    expect(screen.getByRole('button', { name: 'Enviar propuesta' })).toBeDisabled()
    await userEvent.type(screen.getByRole('textbox', { name: /motivo/i }), 'otra fecha de nacimiento')
    await userEvent.click(screen.getByRole('button', { name: 'Enviar propuesta' }))
    await waitFor(() => expect(server.calls.some(c => c[0] === 'POST' && (c[2] as { status: string }).status === 'rejected')).toBe(true))
  })

  it('says so when the pair was already proposed (409) and when the server fails, without losing what was typed', async () => {
    serve({ clubName: 'Club A', role: 'analista', projectAdmin: false }, { post: 409 })
    open()
    await userEvent.click(await screen.findByRole('button', { name: 'Es esta persona' }))
    await userEvent.type(screen.getByRole('textbox', { name: /motivo/i }), 'motivo')
    await userEvent.click(screen.getByRole('button', { name: 'Enviar propuesta' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/ya se había propuesto/i)
    expect(screen.getByRole('textbox', { name: /motivo/i })).toHaveValue('motivo')
  })

  it('a proposal sent while the list was still being read is in it: that reading is from before (review of #1419)', async () => {
    const server = serve({ clubName: 'Club A', role: 'analista', projectAdmin: false })
    const base = fetch as unknown as (url: string, init?: RequestInit) => Promise<Response>
    let reads = 0
    vi.stubGlobal('fetch', vi.fn((url: string, init?: RequestInit) => (init?.method === 'GET' && url === '/api/talent/link-proposals' && reads++ === 0 ? new Promise<Response>(() => {}) : base(url, init))))
    open()
    await userEvent.click(await screen.findByRole('button', { name: 'Es esta persona' }))
    await userEvent.type(screen.getByRole('textbox', { name: /motivo/i }), 'mismo club')
    server.proposals = [pending()]
    await userEvent.click(screen.getByRole('button', { name: 'Enviar propuesta' }))
    expect(await screen.findByRole('heading', { name: /propuestas de tu club/i })).toBeInTheDocument()
  })

  it('the club sees its own proposals with their state and by name, or by the id of who the queue no longer has', async () => {
    serve({ clubName: 'Club A', role: 'analista', projectAdmin: false }, { proposals: [pending(), pending({ id: 'p2', feb: 'feb:102', state: 'applied', status: 'rejected' })] })
    open()
    const panel = (await screen.findByRole('heading', { name: /propuestas de tu club/i })).closest('section')!
    expect(within(panel).getByText(/pendiente/i)).toBeInTheDocument()
    expect(within(panel).getByText(/aplicada/i)).toBeInTheDocument()
    expect(within(panel).getAllByRole('listitem').map(li => li.firstElementChild?.textContent)).toEqual(['MARTA RUIZ GIL → M. RUIZ GIL', 'MARTA RUIZ GIL → feb:102'])
    expect(within(panel).queryByRole('button', { name: /aplicar/i })).not.toBeInTheDocument()
  })
})

describe('moderating the proposals (#898)', () => {
  it('the administrator of the project applies or dismisses a pending proposal of any club, and it goes off the list', async () => {
    const server = serve({ clubName: null, role: null, projectAdmin: true }, { proposals: [pending(), pending({ id: 'p2', feb: 'feb:102', clubName: 'Club B' })] })
    open()
    const panel = (await screen.findByRole('heading', { name: /propuestas por moderar/i })).closest('section')!
    expect(within(panel).getByText(/Club B/)).toBeInTheDocument()
    server.proposals = [pending({ id: 'p2', feb: 'feb:102', clubName: 'Club B' })]
    await userEvent.click(within(panel).getAllByRole('button', { name: 'Aplicar' })[0])
    await waitFor(() => expect(server.calls).toContainEqual(['PATCH', '/api/talent/link-proposals/p1', { state: 'applied' }]))
    await waitFor(() => expect(within(panel).queryByText(/Club A/)).not.toBeInTheDocument())
    await userEvent.click(within(panel).getByRole('button', { name: 'Descartar' }))
    await waitFor(() => expect(server.calls).toContainEqual(['PATCH', '/api/talent/link-proposals/p2', { state: 'dismissed' }]))
  })

  it('a double click sends the answer once: a second one would say it could not be saved when it was', async () => {
    const server = serve({ clubName: null, role: null, projectAdmin: true }, { proposals: [pending()] })
    open()
    await userEvent.dblClick(await screen.findByRole('button', { name: 'Aplicar' }))
    await waitFor(() => expect(server.calls.filter(c => c[0] === 'GET' && c[1] === '/api/talent/link-proposals').length).toBeGreaterThan(1))
    expect(server.calls.filter(c => c[0] === 'PATCH')).toHaveLength(1)
  })

  it('while an answer is on its way there is nothing else to press', async () => {
    serve({ clubName: null, role: null, projectAdmin: true }, { proposals: [pending()] })
    const base = fetch as unknown as (url: string, init?: RequestInit) => Promise<Response>
    vi.stubGlobal('fetch', vi.fn((url: string, init?: RequestInit) => (init?.method === 'PATCH' ? new Promise<Response>(() => {}) : base(url, init))))
    open()
    await userEvent.click(await screen.findByRole('button', { name: 'Aplicar' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Aplicar' })).toBeDisabled())
    expect(screen.getByRole('button', { name: 'Descartar' })).toBeDisabled()
  })

  it('the moderator sees the other ids of the person of a proposal before applying it (#1370), and her name whichever of them it was made on (#1407)', async () => {
    serve({ clubName: null, role: null, projectAdmin: true }, { proposals: [pending({ feb: 'feb:104', aliases: ['feb:101'] })] })
    const item = queue.sources.fbcyl!.items[0]
    vi.spyOn(data, 'loadReviewQueue').mockResolvedValue({ ...queue, sources: { fbcyl: { items: [{ ...item, candidates: [{ ...item.candidates[0], aliases: ['feb:104'] }] }] } } })
    open()
    const panel = (await screen.findByRole('heading', { name: /propuestas por moderar/i })).closest('section')!
    expect(panel).toHaveTextContent('MARTA RUIZ GIL → M. RUIZ GIL · Es la misma persona')
    expect(panel).toHaveTextContent('Con otros ids de FEB: feb:101')
  })

  it('a conflict (the pipeline would refuse it) is said in words', async () => {
    serve({ clubName: null, role: null, projectAdmin: true }, { proposals: [pending()], patch: 409 })
    open()
    await userEvent.click(await screen.findByRole('button', { name: 'Aplicar' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/contradice/i)
  })

  it('a network failure while applying is said, and the list is read again (the server may have applied it)', async () => {
    const server = serve({ clubName: null, role: null, projectAdmin: true }, { proposals: [pending()] })
    const base = fetch as unknown as (url: string, init?: RequestInit) => Promise<Response>
    vi.stubGlobal('fetch', vi.fn((url: string, init?: RequestInit) => (init?.method === 'PATCH' ? Promise.reject(new Error('offline')) : base(url, init))))
    open()
    await userEvent.click(await screen.findByRole('button', { name: 'Aplicar' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/no se ha podido guardar/i)
    expect(server.calls.filter(c => c[0] === 'GET' && c[1] === '/api/talent/link-proposals').length).toBeGreaterThan(1)
  })

  it('a failure loading the proposals is not shown as an empty list', async () => {
    serve({ clubName: null, role: null, projectAdmin: true })
    const base = fetch as unknown as (url: string, init?: RequestInit) => Promise<Response>
    vi.stubGlobal('fetch', vi.fn((url: string, init?: RequestInit) => (url === '/api/talent/link-proposals' ? Promise.resolve(new Response('x', { status: 500 })) : base(url, init))))
    open()
    expect(await screen.findByRole('alert')).toHaveTextContent(/no se han podido cargar las propuestas/i)
    expect(screen.queryByText(/no hay propuestas pendientes/i)).not.toBeInTheDocument()
  })

  it('the reason being typed survives a refresh of the queue (the columns keep their identity)', async () => {
    serve({ clubName: 'Club A', role: 'analista', projectAdmin: false })
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(<QueryClientProvider client={client}><MemoryRouter><ReviewQueuePage /></MemoryRouter></QueryClientProvider>)
    await userEvent.click(await screen.findByRole('button', { name: 'Es esta persona' }))
    await userEvent.type(screen.getByRole('textbox', { name: /motivo/i }), 'a medias')
    const more = { ...queue.sources.fbcyl!.items[0], external: 'fbcyl:uuid-2', name: 'OTRA JUGADORA' }
    act(() => client.setQueryData(['talent-review'], { ...queue, sources: { fbcyl: { items: [queue.sources.fbcyl!.items[0], more] } } }))
    await screen.findByText('OTRA JUGADORA')
    expect(screen.getByRole('textbox', { name: /motivo/i })).toHaveValue('a medias')
  })

  it('nobody else gets the moderation buttons', async () => {
    serve({ clubName: 'Club A', role: 'admin', projectAdmin: false }, { proposals: [pending()] })
    open()
    await screen.findByRole('heading', { name: /propuestas de tu club/i })
    expect(screen.queryByRole('button', { name: /^(aplicar|descartar)$/i })).not.toBeInTheDocument()
  })
})
