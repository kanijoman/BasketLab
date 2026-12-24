import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as data from './data'
import { resetTalentData, setTalentBase } from './data'
import ReviewQueuePage from './ReviewQueuePage'
import type { ReviewCandidate, ReviewItem, ReviewQueueDocument } from './reviewQueue'
import type { LinkDecision } from '../server/store/linkProposals'
import { serveTalentData, TALENT_BASE } from '@/test/talentDataHost'
import { makeWorld, type World } from '@/test/talentWorld'

/** The administrator of the project decides on the queue (#1400): the page of the browser, over the queue the exporter publishes, against the REAL routes of the server and their database (in memory).
 *  The queue of the vectors: two players of FBCYL with two candidates, one of FIBA with one, and one whose only candidate the staff rejected before the publication. */
const owner = { sub: 'g-owner', email: 'owner@basketlab.es', name: 'Owner', hd: 'basketlab.es' }
const REJECTED: LinkDecision = { source: 'fbcyl', external: 'fbcyl:34001-04', feb: 'feb:10103', status: 'rejected', reason: 'Revisión manual' }
const [BRAVO, CARLOS, BEATRIZ, ALFA] = ['JUGADOR01 BRAVO01 PEREZ', 'JUGADOR02 CARLOS02 PEREZ', 'BEATRIZ PRUEBA', 'JUGADOR04 ALFA04 PEREZ']

let w: World
let adminId: string
let writes: string[]
let answer: ((method: string, url: string) => Response | Promise<Response> | null)
beforeEach(async () => {
  localStorage.clear(); sessionStorage.clear(); resetTalentData(); setTalentBase(TALENT_BASE)
  serveTalentData()
  w = await makeWorld()
  const cookie = (await w.signIn(owner)).cookie ?? ''
  adminId = (await w.store.findPerson(owner.sub))!.id
  await w.store.proposals.decide(adminId, REJECTED, w.clock.now)
  writes = []
  answer = () => null
  const files = globalThis.fetch
  globalThis.fetch = vi.fn(async (input: string | URL | Request, init?: RequestInit) => {
    const [url, method] = [String(input), init?.method ?? 'GET']
    if (!url.startsWith('/api/talent/')) return files(input, init)
    if (method !== 'GET') writes.push(method)
    return (await answer(method, url)) ?? w.call(method, url, { cookie, body: init?.body ? JSON.parse(String(init.body)) : undefined })
  }) as unknown as typeof fetch
})
afterEach(() => { vi.restoreAllMocks() })

const open = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter><ReviewQueuePage /></MemoryRouter></QueryClientProvider>)
const caseOf = async (name: string) => (await screen.findByRole('heading', { level: 3, name: new RegExp(name) })).closest('li')!
/** The buttons and the text of a person of a case. */
const personOf = (row: HTMLElement, name: string) => within(row).getByText(name).closest('li')!
const buttons = (el: HTMLElement) => within(el).queryAllByRole('button').map(b => b.textContent)
const press = (el: HTMLElement, name: string) => userEvent.click(within(el).getByRole('button', { name }))
const file = async () => (await w.store.proposals.appliedDecisions()).filter(d => d.external !== REJECTED.external)
const ready = async () => { await screen.findAllByRole('button', { name: 'Es esta persona' }) }

describe('the administrator of the project decides on the queue (#1400)', () => {
  it('in one step and with no reason to write: the case says it, its other people are no longer offered and there is one less to review', async () => {
    open()
    await ready()
    expect(screen.getByRole('heading', { level: 2, name: 'FBCYL: 2 jugadores por revisar' })).toBeInTheDocument()
    const row = await caseOf(BRAVO)
    await press(personOf(row, 'J1. ALPHA'), 'Es esta persona')
    const undo = await within(row).findByRole('button', { name: 'Deshacer' })
    expect(undo).toHaveFocus()                                                                       // the button that had it is gone: the keyboard goes on from here
    expect(personOf(row, 'J1. ALPHA')).toHaveTextContent('Es esta persona')
    expect([buttons(personOf(row, 'J1. ALPHA')), buttons(personOf(row, 'CARLA PRUEBA TRES'))]).toEqual([['Deshacer'], []])
    expect(screen.getByRole('heading', { level: 2, name: 'FBCYL: 1 jugador por revisar' })).toBeInTheDocument()
    expect(await file()).toEqual([{ source: 'fbcyl', external: 'fbcyl:34002-01', feb: 'feb:10101', status: 'linked', reason: 'Revisión manual', by: 'Administrador del proyecto' }])
  })

  it('discarding a person leaves the others to decide, and with nobody left the case is decided', async () => {
    open()
    await ready()
    const row = await caseOf(BRAVO)
    await press(personOf(row, 'J1. ALPHA'), 'No es esta persona')
    await within(row).findByRole('button', { name: 'Deshacer' })
    expect(buttons(personOf(row, 'CARLA PRUEBA TRES'))).toEqual(['Es esta persona', 'No es esta persona'])
    expect(screen.getByRole('heading', { level: 2, name: 'FBCYL: 2 jugadores por revisar' })).toBeInTheDocument()
    await press(personOf(row, 'CARLA PRUEBA TRES'), 'No es esta persona')
    expect(await screen.findByRole('heading', { level: 2, name: 'FBCYL: 1 jugador por revisar' })).toBeInTheDocument()
    expect((await file()).map(d => [d.feb, d.status])).toEqual([['feb:10101', 'rejected'], ['feb:10299', 'rejected']])
  })

  it('the decision acknowledges the other FEB ids the page shows, or the pipeline would not apply it (#1370)', async () => {
    open()
    await ready()
    const row = await caseOf(CARLOS)
    await press(personOf(row, 'J2. ALPHA'), 'Es esta persona')
    await within(row).findByRole('button', { name: 'Deshacer' })
    expect(await file()).toEqual([expect.objectContaining({ feb: 'feb:10102', aliases: ['feb:10199'] })])
  })

  it('«Deshacer» leaves the pair as it was, to decide it again', async () => {
    open()
    await ready()
    const row = await caseOf(BEATRIZ)
    await press(row, 'Es esta persona')
    expect(await screen.findByRole('heading', { level: 2, name: 'FIBA: todo revisado' })).toBeInTheDocument()
    await press(row, 'Deshacer')
    await waitFor(() => expect(buttons(row)).toEqual(['Es esta persona', 'No es esta persona']))
    expect(within(row).getByRole('button', { name: 'Es esta persona' })).toHaveFocus()
    expect(await file()).toEqual([])
    await press(row, 'No es esta persona')
    await within(row).findByRole('button', { name: 'Deshacer' })
    expect((await file()).map(d => d.status)).toEqual(['rejected'])
  })

  it('a double click on a decision does not undo it: «Deshacer» appears under the pointer and the second click is not for it', async () => {
    open()
    await ready()
    const row = await caseOf(BEATRIZ)
    await press(row, 'No es esta persona')
    fireEvent.click(await within(row).findByRole('button', { name: 'Deshacer' }), { detail: 2 })
    await new Promise(resolve => setTimeout(resolve, 30))
    expect([writes, buttons(row)]).toEqual([['POST'], ['Deshacer']])
  })

  it('nor does a double click on «Deshacer» link the player to who appears under the pointer', async () => {
    open()
    await ready()
    const row = await caseOf(BEATRIZ)
    await press(row, 'No es esta persona')
    await userEvent.click(await within(row).findByRole('button', { name: 'Deshacer' }))
    fireEvent.click(await within(row).findByRole('button', { name: 'Es esta persona' }), { detail: 2 })
    await new Promise(resolve => setTimeout(resolve, 30))
    expect([writes, await file()]).toEqual([['POST', 'DELETE'], []])
  })
})

describe('what is already decided does not get in the way and can be undone (#1400)', () => {
  it('what was decided before this visit is hidden, in the queue or already out of it; asked for, it is in its place with «Deshacer»', async () => {
    await w.store.proposals.decide(adminId, { source: 'fbcyl', external: 'fbcyl:34002-01', feb: 'feb:10101', status: 'linked', reason: 'x' }, w.clock.now)          // yesterday, and not published yet
    open()
    await ready()
    expect(screen.getAllByRole('heading', { level: 3 }).map(h => h.textContent)).toEqual([expect.stringContaining(CARLOS), expect.stringContaining(BEATRIZ)])
    await userEvent.click(screen.getByRole('checkbox', { name: 'Ver también los ya decididos (2)' }))
    expect(personOf(await caseOf(BRAVO), 'J1. ALPHA')).toHaveTextContent('Es esta persona')
    const old = await caseOf(ALFA)
    expect(personOf(old, 'J3. ALPHA')).toHaveTextContent('No es esta persona')
    await press(old, 'Deshacer')
    await waitFor(() => expect(buttons(old)).toEqual(['Es esta persona', 'No es esta persona']))
    expect(screen.getByRole('heading', { level: 2, name: 'FBCYL: 2 jugadores por revisar' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('checkbox', { name: 'Ver también los ya decididos (1)' }))
    expect(await caseOf(ALFA)).toBeInTheDocument()                                                   // it waits again: it is not hidden
    expect(screen.queryByText(new RegExp(BRAVO))).not.toBeInTheDocument()
  })

  it('what is decided now stays where it was: the list does not move under the pointer', async () => {
    open()
    await ready()
    const names = () => screen.getAllByRole('heading', { level: 3 }).map(h => h.textContent)
    const before = names()
    await press(await caseOf(BEATRIZ), 'Es esta persona')
    await screen.findByRole('heading', { level: 2, name: 'FIBA: todo revisado' })
    expect(names()).toEqual(before)
  })

  it('with everything decided it says there is nothing to review, and what was decided is still at hand', async () => {
    const all: Array<[LinkDecision['source'], string, string]> = [['fbcyl', 'fbcyl:34002-01', 'feb:10101'], ['fbcyl', 'fbcyl:34003-02', 'feb:10100'], ['fiba', 'fiba:191093', 'feb:10200']]
    for (const [source, external, feb] of all) await w.store.proposals.decide(adminId, { source, external, feb, status: 'linked', reason: 'x' }, w.clock.now)
    open()
    expect(await screen.findByText('No hay enlaces pendientes de revisión.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('checkbox', { name: 'Ver también los ya decididos (4)' }))
    expect(screen.getAllByRole('button', { name: 'Deshacer' })).toHaveLength(4)
    expect(screen.queryByText('No hay enlaces pendientes de revisión.')).not.toBeInTheDocument()
  })

  it('a decision that no longer counts because FEB gave the person another id is not hidden: it says so and the case waits', async () => {
    await w.store.proposals.decide(adminId, { source: 'fbcyl', external: 'fbcyl:34003-02', feb: 'feb:10102', status: 'linked', reason: 'x' }, w.clock.now)          // it did not know of feb:10199
    open()
    await ready()
    expect(screen.getByRole('heading', { level: 2, name: 'FBCYL: 2 jugadores por revisar' })).toBeInTheDocument()
    const row = await caseOf(CARLOS)
    expect(personOf(row, 'J2. ALPHA')).toHaveTextContent('Ya no cuenta: FEB le ha dado otro id (feb:10199). Deshazla y decide de nuevo.')
    await press(row, 'Deshacer')
    await waitFor(() => expect(buttons(personOf(row, 'J2. ALPHA'))).toEqual(['Es esta persona', 'No es esta persona']))
  })
})

describe('deciding together with the clubs (#1400)', () => {
  async function proposed(feb: string, status: LinkDecision['status'] = 'linked') {
    const club = await w.store.createClub('Club A')
    await w.store.invite(club.id, 'ana@gmail.com', 'analista', w.clock.now - 10)
    await w.signIn({ sub: 'g-ana', email: 'ana@gmail.com', name: 'Ana' })
    const ana = (await w.store.findPerson('g-ana'))!.id
    await w.store.proposals.propose(club.id, ana, { source: 'fbcyl', external: 'fbcyl:34002-01', feb, status, reason: 'jugó con nosotros' }, w.clock.now)
  }

  it('what a club proposed is waiting on top; deciding the same on the list applies its proposal and says whose it is', async () => {
    await proposed('feb:10101')
    open()
    await ready()
    expect(screen.getByRole('heading', { level: 2, name: 'Propuestas por moderar' }).closest('section')).toHaveTextContent(`${BRAVO} → J1. ALPHA · Es la misma persona`)
    const row = await caseOf(BRAVO)
    await press(personOf(row, 'J1. ALPHA'), 'Es esta persona')
    await within(row).findByRole('button', { name: 'Deshacer' })
    expect(personOf(row, 'J1. ALPHA')).toHaveTextContent('A propuesta de Club A')
    expect(screen.queryByRole('heading', { name: 'Propuestas por moderar' })).not.toBeInTheDocument()          // nothing left to answer
    expect((await file()).map(d => d.by)).toEqual(['Club A'])
  })

  it('applying a proposal decides its case on the list', async () => {
    await proposed('feb:10101')
    open()
    await ready()
    await userEvent.click(screen.getByRole('button', { name: 'Aplicar' }))
    expect(await within(await caseOf(BRAVO)).findByRole('button', { name: 'Deshacer' })).toBeInTheDocument()
  })
})

describe('when a decision cannot be saved (#1400)', () => {
  it('somebody decided meanwhile in another tab: it says so and shows what there is', async () => {
    open()
    await ready()
    const row = await caseOf(BRAVO)
    await w.store.proposals.decide(adminId, { source: 'fbcyl', external: 'fbcyl:34002-01', feb: 'feb:10299', status: 'linked', reason: 'x' }, w.clock.now)
    await press(personOf(row, 'J1. ALPHA'), 'Es esta persona')
    expect(await within(row).findByRole('alert')).toHaveTextContent(/contradice otra ya aplicada/i)
    await waitFor(() => expect(buttons(personOf(row, 'CARLA PRUEBA TRES'))).toEqual(['Deshacer']))
  })

  it.each<[string, () => Response | Promise<Response>, RegExp]>([
    ['the network fails', () => Promise.reject(new Error('offline')), /no se ha podido guardar/i],
    ['the server fails', () => new Response('x', { status: 500 }), /no se ha podido guardar/i],
    ['the session ended', () => Response.json({ error: 'no_session' }, { status: 401 }), /tu sesión ha caducado/i],
  ])('%s: it says so and the buttons are still there', async (_name, reply, said) => {
    open()
    await ready()
    answer = method => (method === 'POST' ? reply() : null)
    const row = await caseOf(BEATRIZ)
    await press(row, 'Es esta persona')
    expect(await within(row).findByRole('alert')).toHaveTextContent(said)
    expect(buttons(row)).toEqual(['Es esta persona', 'No es esta persona'])
  })

  it('the answer got lost but the server had saved it: the list is read again and shows the decision', async () => {
    open()
    await ready()
    answer = async method => {
      if (method !== 'POST') return null as unknown as Response
      await w.store.proposals.decide(adminId, { source: 'fiba', external: 'fiba:191093', feb: 'feb:10200', status: 'linked', reason: 'x' }, w.clock.now)
      throw new Error('the connection was cut')
    }
    const row = await caseOf(BEATRIZ)
    await press(row, 'Es esta persona')
    expect(await within(row).findByRole('button', { name: 'Deshacer' })).toBeInTheDocument()
  })

  it('if what is decided cannot be read there is nothing to press: nobody decides on a list that may be behind; it is asked once, and again with «Reintentar»', async () => {
    let asked = 0
    answer = (method, url) => (method === 'GET' && url === '/api/talent/link-proposals' ? (asked += 1, new Response('x', { status: 500 })) : null)
    open()
    expect(await screen.findByRole('alert')).toHaveTextContent(/no se han podido cargar.*no se puede decidir/i)
    expect(await caseOf(BRAVO)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Es esta persona' })).not.toBeInTheDocument()
    await new Promise(resolve => setTimeout(resolve, 50))
    expect(asked).toBe(1)                                                                            // a panel that asked again each time it appeared would never stop
    answer = () => null
    await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }))
    await ready()
  })
})

describe('two players of one source with the same person (#1401)', () => {
  it('once linked to one, the other case says it before giving her a second one', async () => {
    const person = (over: Partial<ReviewCandidate> = {}): ReviewCandidate => ({ feb: 'feb:1', name: 'M. RUIZ GIL', birth: null, trail: [], shared: [], ...over })
    const player = (external: string, name: string): ReviewItem => ({ external, name, birth: null, clubs: [], method: 'name', trail: [], candidates: [person()] })
    const queue: ReviewQueueDocument = { format: 2, sources: { fbcyl: { items: [player('fbcyl:a', 'MARIO RUIZ GIL'), player('fbcyl:b', 'MARTA RUIZ GIL')] } } }
    vi.spyOn(data, 'loadReviewQueue').mockResolvedValue(queue)
    open()
    await ready()
    await press(await caseOf('MARTA'), 'Es esta persona')
    await waitFor(async () => expect(await caseOf('MARIO')).toHaveTextContent('Ya enlazada en FBCYL como MARTA RUIZ GIL'))
    expect(await caseOf('MARTA')).not.toHaveTextContent('Ya enlazada')
  })
})
