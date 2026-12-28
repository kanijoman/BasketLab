import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as data from './data'
import { resetTalentData, setTalentBase } from './data'
import ReviewQueuePage from './ReviewQueuePage'
import type { ReviewCandidate, ReviewItem, ReviewQueueDocument, ReviewSource } from './reviewQueue'
import type { LinkDecision } from '../server/store/linkProposals'
import { staffBrowser, type StaffBrowser } from '@/test/staffBrowser'
import { serveTalentData, TALENT_BASE } from '@/test/talentDataHost'
import { makeWorld, type World } from '@/test/talentWorld'

/** The administrator of the project decides on the queue (#1400): the page of the browser, over the queue the exporter publishes, against the REAL routes of the server and their database (in memory).
 *  The queue of the vectors: two players of FBCYL with two candidates, one of FIBA with one, and one whose only candidate the staff rejected before the publication. */
const owner = { sub: 'g-owner', email: 'owner@basketlab.es', name: 'Owner', hd: 'basketlab.es' }
const REJECTED: LinkDecision = { source: 'fbcyl', external: 'fbcyl:34001-04', feb: 'feb:10103', status: 'rejected', reason: 'Revisión manual' }
const [BRAVO, CARLOS, BEATRIZ, ALFA] = ['JUGADOR01 BRAVO01 PEREZ', 'JUGADOR02 CARLOS02 PEREZ', 'BEATRIZ PRUEBA', 'JUGADOR04 ALFA04 PEREZ']

const LIST = '/api/talent/link-proposals'

let w: World
let browser: StaffBrowser
let adminId: string
beforeEach(async () => {
  localStorage.clear(); sessionStorage.clear(); resetTalentData(); setTalentBase(TALENT_BASE)
  serveTalentData()
  w = await makeWorld()
  browser = staffBrowser(w)
  browser.cookie = (await w.signIn(owner)).cookie ?? ''
  adminId = (await w.store.findPerson(owner.sub))!.id
  await w.store.proposals.decide(adminId, REJECTED, w.clock.now)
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
/** An answer that waits until the test lets it pass. */
const held = () => { let pass = () => {}; const gate = new Promise<void>(resolve => { pass = resolve }); return { gate, pass: () => pass() } }
const soon = () => new Promise(resolve => setTimeout(resolve, 30))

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

  it('the decision says the other FEB ids of the person, which the page shows (#1370)', async () => {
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
    expect([browser.writes, buttons(row)]).toEqual([['POST'], ['Deshacer']])
  })

  it('nor does a double click on «Deshacer» link the player to who appears under the pointer', async () => {
    open()
    await ready()
    const row = await caseOf(BEATRIZ)
    await press(row, 'No es esta persona')
    await userEvent.click(await within(row).findByRole('button', { name: 'Deshacer' }))
    fireEvent.click(await within(row).findByRole('button', { name: 'Es esta persona' }), { detail: 2 })
    await new Promise(resolve => setTimeout(resolve, 30))
    expect([browser.writes, await file()]).toEqual([['POST', 'DELETE'], []])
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

  it('what was decided before, undone and decided again is of this visit: it does not vanish on being saved (review of #1402)', async () => {
    await w.store.proposals.decide(adminId, { source: 'fbcyl', external: 'fbcyl:34002-01', feb: 'feb:10101', status: 'linked', reason: 'x' }, w.clock.now)
    open()
    await ready()
    await userEvent.click(screen.getByRole('checkbox', { name: 'Ver también los ya decididos (2)' }))
    const row = await caseOf(ALFA)
    await press(row, 'Deshacer')
    await within(row).findByRole('button', { name: 'Es esta persona' })
    await userEvent.click(screen.getByRole('checkbox', { name: 'Ver también los ya decididos (1)' }))
    await press(await caseOf(ALFA), 'No es esta persona')                                            // the same answer as the first time
    await screen.findByRole('heading', { level: 2, name: 'FBCYL: 1 jugador por revisar' })
    expect(buttons(await caseOf(ALFA))).toEqual(['Deshacer'])
    expect(screen.getByRole('checkbox', { name: 'Ver también los ya decididos (1)' })).toBeInTheDocument()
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

  it.each(['feb:10102', 'feb:10199'])('a decision is on the person, whichever of her FEB ids it was taken on (%s): it counts and can be undone, as in the pipeline (#1407)', async feb => {
    await w.store.proposals.decide(adminId, { source: 'fbcyl', external: 'fbcyl:34003-02', feb, status: 'linked', reason: 'x' }, w.clock.now)                      // it did not know of the other id
    open()
    await ready()
    expect(screen.getByRole('heading', { level: 2, name: 'FBCYL: 1 jugador por revisar' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('checkbox', { name: 'Ver también los ya decididos (2)' }))
    const row = await caseOf(CARLOS)
    expect(personOf(row, 'J2. ALPHA')).toHaveTextContent('Es esta persona')
    expect(row).not.toHaveTextContent('Ya no cuenta')
    await press(row, 'Deshacer')
    await waitFor(() => expect(buttons(personOf(row, 'J2. ALPHA'))).toEqual(['Es esta persona', 'No es esta persona']))
    expect(await file()).toEqual([])
  })

  it('with a decision on two of her ids, the one on the id she has today is the one that counts, as in the pipeline (#1407)', async () => {
    for (const [feb, status] of [['feb:10199', 'linked'], ['feb:10102', 'rejected']] as const) await w.store.proposals.decide(adminId, { source: 'fbcyl', external: 'fbcyl:34003-02', feb, status, reason: 'x' }, w.clock.now)
    open()
    await ready()
    expect(screen.getByRole('heading', { level: 2, name: 'FBCYL: 2 jugadores por revisar' })).toBeInTheDocument()
    expect(personOf(await caseOf(CARLOS), 'J2. ALPHA')).toHaveTextContent('No es esta persona')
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

  it('says whose it is too when the club proposed it after the page was opened (review of #1402)', async () => {
    open()
    await ready()
    await proposed('feb:10101')
    const row = await caseOf(BRAVO)
    await press(personOf(row, 'J1. ALPHA'), 'Es esta persona')
    await within(row).findByRole('button', { name: 'Deshacer' })
    expect(personOf(row, 'J1. ALPHA')).toHaveTextContent('A propuesta de Club A')
  })

  it.each<[string, boolean]>([
    ['began while the decision was being saved', true],
    ['had begun just before', false],
  ])('a list that %s says neither that it is undecided nor that the proposal still waits, however late it arrives (review of #1402)', async (_name, during) => {
    await proposed('feb:10101', 'rejected')
    open()
    await ready()
    const [saving, reading] = [held(), held()]
    let reads = 0
    browser.answer = async (method, url) => {
      if (method === 'POST' && during) await saving.gate
      if (method !== 'GET' || url !== LIST || (reads += 1) > 1) return null as unknown as Response
      const now = await w.call(method, url, { cookie: browser.cookie })                                             // what there is at this moment, with the proposal answered and the pair undecided
      await reading.gate
      return now
    }
    const row = await caseOf(BEATRIZ)
    if (during) await press(row, 'Es esta persona')
    await userEvent.click(screen.getByRole('button', { name: 'Descartar' }))
    await waitFor(() => expect(reads).toBe(1))
    if (!during) await press(row, 'Es esta persona')
    await soon()
    saving.pass()
    await within(row).findByRole('button', { name: 'Deshacer' })
    reading.pass()
    await waitFor(() => expect(screen.queryByRole('heading', { name: 'Propuestas por moderar' })).not.toBeInTheDocument())
    await soon()
    expect(buttons(row)).toEqual(['Deshacer'])
  })

  it('applying a proposal decides its case on the list', async () => {
    await proposed('feb:10101')
    open()
    await ready()
    await userEvent.click(screen.getByRole('button', { name: 'Aplicar' }))
    expect(await within(await caseOf(BRAVO)).findByRole('button', { name: 'Deshacer' })).toBeInTheDocument()
  })

  it.each<[string, 'applied' | 'dismissed']>([['Aplicar', 'applied'], ['Descartar', 'dismissed']])('«%s» whose answer got lost after it was saved: nothing failed, and nothing says so (review of #1402)', async (button, state) => {
    await proposed('feb:10101')
    open()
    await ready()
    browser.answer = async method => {
      if (method !== 'PATCH') return null as unknown as Response
      await w.store.proposals.resolve((await w.store.proposals.listForProject()).find(p => p.state === 'pending')!.id, adminId, state, w.clock.now)
      throw new Error('the connection was cut')
    }
    await userEvent.click(screen.getByRole('button', { name: button }))
    await waitFor(() => expect(screen.queryByRole('button', { name: button })).not.toBeInTheDocument())
    await soon()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(buttons(personOf(await caseOf(BRAVO), 'J1. ALPHA'))).toEqual(state === 'applied' ? ['Deshacer'] : ['Es esta persona', 'No es esta persona'])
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
    browser.answer = method => (method === 'POST' ? reply() : null)
    const row = await caseOf(BEATRIZ)
    await press(row, 'Es esta persona')
    expect(await within(row).findByRole('alert')).toHaveTextContent(said)
    expect(buttons(row)).toEqual(['Es esta persona', 'No es esta persona'])
  })

  it('the answer got lost but the server had saved it: the list is read again and shows the decision', async () => {
    open()
    await ready()
    browser.answer = async method => {
      if (method !== 'POST') return null as unknown as Response
      await w.store.proposals.decide(adminId, { source: 'fiba', external: 'fiba:191093', feb: 'feb:10200', status: 'linked', reason: 'x' }, w.clock.now)
      throw new Error('the connection was cut')
    }
    const row = await caseOf(BEATRIZ)
    await press(row, 'Es esta persona')
    const undo = await within(row).findByRole('button', { name: 'Deshacer' })
    expect(within(row).queryByRole('alert')).not.toBeInTheDocument()                                 // «no se ha podido guardar» would be false: it is there (review of #1402)
    await userEvent.click(undo)
    await waitFor(() => expect(buttons(row)).toEqual(['Es esta persona', 'No es esta persona']))
    expect(within(row).queryByRole('alert')).not.toBeInTheDocument()
  })

  it('the same with «Deshacer»: if it was done there is nothing to tell, now or after deciding again; if it was not, it says so (review of #1402)', async () => {
    open()
    await ready()
    const row = await caseOf(BEATRIZ)
    await press(row, 'Es esta persona')
    await within(row).findByRole('button', { name: 'Deshacer' })
    browser.answer = method => (method === 'DELETE' ? new Response('x', { status: 500 }) : null)
    await press(row, 'Deshacer')
    expect(await within(row).findByRole('alert')).toHaveTextContent(/no se ha podido guardar/i)
    expect(buttons(row)).toEqual(['Deshacer'])
    browser.answer = async method => {
      if (method !== 'DELETE') return null as unknown as Response
      await w.store.proposals.undo((await w.store.proposals.listForProject()).find(p => p.external === 'fiba:191093')!.id, adminId, w.clock.now)
      throw new Error('the connection was cut')
    }
    await press(row, 'Deshacer')
    await waitFor(() => expect(buttons(row)).toEqual(['Es esta persona', 'No es esta persona']))
    expect(within(row).queryByRole('alert')).not.toBeInTheDocument()
    browser.answer = () => null
    await press(row, 'No es esta persona')
    await within(row).findByRole('button', { name: 'Deshacer' })
    expect(within(row).queryByRole('alert')).not.toBeInTheDocument()
  })

  it('another tab decided the opposite on the same pair: it shows that decision and why this one was not saved', async () => {
    open()
    await ready()
    await w.store.proposals.decide(adminId, { source: 'fiba', external: 'fiba:191093', feb: 'feb:10200', status: 'rejected', reason: 'x' }, w.clock.now)
    const row = await caseOf(BEATRIZ)
    await press(row, 'Es esta persona')
    expect(await within(row).findByRole('alert')).toHaveTextContent(/contradice otra ya aplicada/i)
    await waitFor(() => expect(buttons(row)).toEqual(['Deshacer']))
    expect(row).toHaveTextContent('No es esta persona')
    expect(within(row).getByRole('alert')).toBeInTheDocument()
  })

  it('with no network for a while the list stays as it was, says that it may be behind and lets one go on: the server refuses what contradicts it (review of #1402)', async () => {
    open()
    await ready()
    const names = () => screen.getAllByRole('heading', { level: 3 }).map(h => h.textContent)
    const before = names()
    browser.answer = (_method, url) => (url === LIST || url.includes('link-decisions') ? new Response('x', { status: 500 }) : null)          // neither saves nor reads
    const row = await caseOf(BEATRIZ)
    await press(row, 'Es esta persona')
    expect(await screen.findByText(/no se ha podido actualizar/i)).toHaveTextContent('No se ha podido actualizar la lista: puede faltar lo último que se ha decidido.')
    expect(screen.queryByText(/no se puede decidir/i)).not.toBeInTheDocument()
    expect([names(), buttons(row)]).toEqual([before, ['Es esta persona', 'No es esta persona']])
    await w.store.proposals.decide(adminId, { source: 'fbcyl', external: 'fbcyl:34002-01', feb: 'feb:10101', status: 'linked', reason: 'x' }, w.clock.now)          // meanwhile, in another tab
    browser.answer = () => null
    await press(row, 'Es esta persona')                                                              // here, without going up to «Reintentar»
    await within(row).findByRole('button', { name: 'Deshacer' })
    await waitFor(() => expect(screen.queryByText(/no se ha podido actualizar/i)).not.toBeInTheDocument())
    await waitFor(async () => expect(buttons(personOf(await caseOf(BRAVO), 'J1. ALPHA'))).toEqual(['Deshacer']))                // and it caught up with the rest
  })

  it('if what is decided cannot be read there is nothing to press: nobody decides on a list that may be behind; it is asked once, and again with «Reintentar»', async () => {
    let asked = 0
    browser.answer = (method, url) => (method === 'GET' && url === '/api/talent/link-proposals' ? (asked += 1, new Response('x', { status: 500 })) : null)
    open()
    expect(await screen.findByRole('alert')).toHaveTextContent(/no se han podido cargar.*no se puede decidir/i)
    expect(await caseOf(BRAVO)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Es esta persona' })).not.toBeInTheDocument()
    await new Promise(resolve => setTimeout(resolve, 50))
    expect(asked).toBe(1)                                                                            // a panel that asked again each time it appeared would never stop
    browser.answer = () => null
    await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }))
    await ready()
  })
})

describe('with a queue made by hand, for what the vectors do not have', () => {
  const person = (over: Partial<ReviewCandidate> = {}): ReviewCandidate => ({ feb: 'feb:1', name: 'M. RUIZ GIL', birth: null, trail: [], shared: [], ...over })
  const player = (external: string, name: string | null, over: Partial<ReviewCandidate> = {}): ReviewItem => ({ external, name, birth: null, clubs: [], method: 'name', trail: [], candidates: [person(over)] })
  const serveQueue = (block: ReviewQueueDocument['sources']['fbcyl'], source: ReviewSource = 'fbcyl') => vi.spyOn(data, 'loadReviewQueue').mockResolvedValue({ format: 2, sources: { [source]: block } })

  it('a link the pipeline has nobody to apply to is not given for decided: it says so and can be undone; «no es esta persona» needs nobody (review of #1402)', async () => {
    serveQueue({ items: [], decided: [player('fbcyl:a', 'MARIO RUIZ GIL', { orphan: true }), player('fbcyl:b', null, { orphan: true })] })
    for (const [external, status] of [['fbcyl:a', 'linked'], ['fbcyl:b', 'rejected']] as const) await w.store.proposals.decide(adminId, { source: 'fbcyl', external, feb: 'feb:1', status, reason: 'x' }, w.clock.now)
    open()
    expect(await screen.findByRole('heading', { level: 2, name: 'FBCYL: 1 jugador por revisar' })).toBeInTheDocument()
    const row = await caseOf('MARIO')
    expect(row).toHaveTextContent('Ya no cuenta: la regla ya no ve posible esta pareja, o uno de los dos ya no está en los datos. Puedes deshacerla.')
    await userEvent.click(screen.getByRole('checkbox', { name: 'Ver también los ya decididos (1)' }))
    const nameless = await caseOf('fbcyl:b')
    expect(nameless).toHaveTextContent('No es esta persona')
    expect(nameless).not.toHaveTextContent('Ya no cuenta')
    await press(row, 'Deshacer')
    await waitFor(() => expect(buttons(row)).toEqual(['Es esta persona', 'No es esta persona']))
  })

  it('two ids of FEB that the staff told apart are among the decided ones, each with its number (their names are the same), and can be put together again (#1413)', async () => {
    serveQueue({ items: [], decided: [{ ...player('feb:2', 'M. RUIZ GIL'), method: null }] }, 'feb')
    await w.store.proposals.decide(adminId, { source: 'feb', external: 'feb:1', feb: 'feb:2', status: 'rejected', reason: 'x' }, w.clock.now)          // two ids have no order: it was taken from the other one
    open()
    expect(await screen.findByText('No hay enlaces pendientes de revisión.')).toBeInTheDocument()
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Ver también los ya decididos (1)' }))
    expect(screen.getByRole('heading', { level: 2, name: 'Ids de FEB: todo revisado' })).toBeInTheDocument()
    const row = await caseOf('M. RUIZ GIL')
    expect(within(row).getAllByText(/^Id de FEB/).map(line => line.textContent)).toEqual(['Id de FEB: feb:2', 'Id de FEB: feb:1'])
    await press(row, 'Deshacer')
    await waitFor(() => expect(buttons(row)).toEqual(['Es esta persona', 'No es esta persona']))
    expect(await file()).toEqual([])
  })

  it('a person of FEB may have three ids: that one of them is hers says nothing against another (#1413)', async () => {
    serveQueue({ items: [], decided: [player('feb:2', 'M. RUIZ GIL'), player('feb:3', 'M. RUIZ')] }, 'feb')
    await w.store.proposals.decide(adminId, { source: 'feb', external: 'feb:3', feb: 'feb:1', status: 'linked', reason: 'x' }, w.clock.now)
    open()
    await ready()
    expect(await caseOf('M. RUIZ GIL')).not.toHaveTextContent('Ya enlazada')
  })

  it('once a player is linked to a person, the other case that has her says it before giving her a second one (#1401)', async () => {
    serveQueue({ items: [player('fbcyl:a', 'MARIO RUIZ GIL'), player('fbcyl:b', 'MARTA RUIZ GIL')] })
    open()
    await ready()
    await press(await caseOf('MARTA'), 'Es esta persona')
    await waitFor(async () => expect(await caseOf('MARIO')).toHaveTextContent('Ya enlazada en FBCYL como MARTA RUIZ GIL'))
    expect(await caseOf('MARTA')).not.toHaveTextContent('Ya enlazada')
  })

  it('but not when the decision that counts for the first one, on the id she has today, is that it is not her (review of #1415)', async () => {
    serveQueue({ items: [player('fbcyl:a', 'MARIO RUIZ GIL', { aliases: ['feb:9'] }), player('fbcyl:b', 'MARTA RUIZ GIL', { aliases: ['feb:9'] })] })
    for (const [feb, status] of [['feb:9', 'linked'], ['feb:1', 'rejected']] as const) await w.store.proposals.decide(adminId, { source: 'fbcyl', external: 'fbcyl:b', feb, status, reason: 'x' }, w.clock.now)
    open()
    await ready()
    expect(await caseOf('MARIO')).not.toHaveTextContent('Ya enlazada')
  })

  it('also when the first one was linked to another FEB id of hers (#1407)', async () => {
    serveQueue({ items: [player('fbcyl:a', 'MARIO RUIZ GIL', { aliases: ['feb:9'] }), player('fbcyl:b', 'MARTA RUIZ GIL', { aliases: ['feb:9'] })] })
    await w.store.proposals.decide(adminId, { source: 'fbcyl', external: 'fbcyl:b', feb: 'feb:9', status: 'linked', reason: 'x' }, w.clock.now)
    open()
    await ready()
    expect(await caseOf('MARIO')).toHaveTextContent('Ya enlazada en FBCYL como MARTA RUIZ GIL')
  })
})
