import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { RefObject } from 'react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as data from './data'
import { resetTalentData, setTalentBase } from './data'
import PlayerPage from './PlayerPage'
import type { PersonLink } from './reviewQueue'
import type { LinkDecision } from '../server/store/linkProposals'
import { staffBrowser, type StaffBrowser } from '@/test/staffBrowser'
import { readTalent, serveTalentData, TALENT_BASE } from '@/test/talentDataHost'
import { makeWorld, type World } from '@/test/talentWorld'
import type { WebDataHost } from '@/test/webDataHost'

/** The administrator of the project says in the profile of a person that one of its links is somebody else (#1413): the page of the browser, over the publication of the exporter, against the REAL routes of the server
 *  and their database (in memory). In the vectors Ana is a player of FBCYL too, and J2. ALPHA had another id of FEB. */
const printed: { ref?: RefObject<HTMLElement | SVGElement> } = {}
vi.mock('@/components/ui/ExportButton', () => ({ default: ({ captureRef }: { captureRef?: RefObject<HTMLElement> }) => { printed.ref = captureRef; return <button>Exportar</button> } }))

const owner = { sub: 'g-owner', email: 'owner@basketlab.es', name: 'Owner', hd: 'basketlab.es' }
const [ANA, J1, J2, OLD_J2, ANA_FBCYL] = ['feb:10100', 'feb:10101', 'feb:10102', 'feb:10199', 'fbcyl:34004-08']
const LIST = '/api/talent/link-proposals'
const TITLE = 'Enlaces de esta ficha'

let w: World
let host: WebDataHost
let browser: StaffBrowser
let adminId: string
beforeEach(async () => {
  localStorage.clear(); sessionStorage.clear(); resetTalentData(); setTalentBase(TALENT_BASE)
  host = serveTalentData()
  w = await makeWorld()
  browser = staffBrowser(w)
  browser.cookie = (await w.signIn(owner)).cookie ?? ''
  adminId = (await w.store.findPerson(owner.sub))!.id
})
afterEach(() => { vi.restoreAllMocks() })

const soon = () => new Promise(resolve => setTimeout(resolve, 30))
const linksFile = () => (JSON.parse(readTalent('index.json')) as { links: { file: string } }).links.file
async function open(personId: string): Promise<QueryClient> {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[`/jugador/${encodeURIComponent(personId)}`]}><Routes><Route path="/jugador/:personId" element={<PlayerPage />} /></Routes></MemoryRouter>
    </QueryClientProvider>,
  )
  await screen.findByRole('heading', { level: 1 })
  return client
}
const card = async () => (await screen.findByRole('heading', { level: 2, name: TITLE })).closest('section')!
const linkOf = async (name: string | RegExp) => (await within(await card()).findByRole('heading', { level: 3, name })).closest('li')!
const buttons = (el: HTMLElement) => within(el).queryAllByRole('button').map(b => b.textContent)
const press = async (el: HTMLElement, name: string) => userEvent.click(await within(el).findByRole('button', { name }))          // the links may be there before what is decided on them
const undoIn = (el: HTMLElement) => within(el).findByRole('button', { name: 'Deshacer' })
const NO = 'No es esta persona'
const file = () => w.store.proposals.appliedDecisions()
const decide = (d: Omit<LinkDecision, 'reason'>) => w.store.proposals.decide(adminId, { ...d, reason: 'x' }, w.clock.now)
/** The links of a person made by hand, for what the vectors do not have. */
const link = (over: Partial<PersonLink>): PersonLink => ({ source: 'fbcyl', external: ANA_FBCYL, name: 'ANA PRUEBA', birth: null, clubs: [], method: 'name+club', trail: [], shared: ['DELTA'], ...over })
const serveLinks = (...links: PersonLink[]) => vi.spyOn(data, 'loadPersonLinks').mockResolvedValue({ format: 1, persons: { [ANA]: links } })

describe('the links of a profile, for the administrator of the project (#1413)', () => {
  it('say who the person is in the other source, where that player was and why the rule linked them, with a way there from the top', async () => {
    await open(ANA)
    const row = await linkOf('FBCYL: JUGADOR08 DELTA08 PEREZ')
    expect(row).toHaveTextContent('DELTA · Primera Nacional Femenina · 2026/2027')
    expect(row).toHaveTextContent('Por qué se enlazó: mismo nombre y un club en común (DELTA).')
    expect(within(screen.getByRole('navigation', { name: 'En esta ficha' })).getByRole('link', { name: 'Enlaces' })).toHaveAttribute('href', `#${(await card()).id}`)
  })

  it('«No es esta persona» is saved at once as the pipeline reads it, with the keyboard on «Deshacer», which leaves the link as it was', async () => {
    await open(ANA)
    const row = await linkOf(/^FBCYL/)
    await waitFor(() => expect(buttons(row)).toEqual([NO]))                                           // somebody linked them already: there is nothing else to say
    await press(row, NO)
    expect(await undoIn(row)).toHaveFocus()
    expect(row).toHaveTextContent(NO)
    expect(await file()).toEqual([{ source: 'fbcyl', external: ANA_FBCYL, feb: ANA, status: 'rejected', reason: 'Revisión manual', by: 'Administrador del proyecto' }])
    await press(row, 'Deshacer')
    await waitFor(() => expect(buttons(row)).toEqual([NO]))
    expect(within(row).getByRole('button', { name: NO })).toHaveFocus()
    expect(await file()).toEqual([])
  })

  it('another id of FEB of the person is one of them: its number, where it was and why, and it can be told apart', async () => {
    await open(J2)
    const row = await linkOf('Otro id de FEB: J2. ALPHA')
    expect(row).toHaveTextContent('Id de FEB: feb:10199')
    expect(within(row).getByText('ALPHA · 2025/2026')).toBeInTheDocument()                           // on a roster or in a game: the link does not know which
    expect(row).toHaveTextContent('Por qué se enlazó: el mismo nombre, entero o abreviado, en el mismo equipo y la misma temporada.')
    await press(row, NO)
    await undoIn(row)
    expect(await file()).toEqual([{ source: 'feb', external: OLD_J2, feb: J2, status: 'rejected', reason: 'Revisión manual', by: 'Administrador del proyecto' }])
  })

  it('a decision says the other ids of the person: whoever is told apart from her is told apart from all of them', async () => {
    serveLinks(link({}), link({ source: 'feb', external: 'feb:6', name: 'ANA SEIS' }), link({ source: 'feb', external: 'feb:5', name: 'ANA CINCO' }))
    await open(ANA)
    for (const name of ['FBCYL: ANA PRUEBA', 'Otro id de FEB: ANA CINCO']) {
      await press(await linkOf(name), NO)
      await undoIn(await linkOf(name))
    }
    expect((await file()).map(d => [d.external, d.feb, d.aliases])).toEqual([[ANA_FBCYL, ANA, ['feb:5', 'feb:6']], ['feb:5', ANA, ['feb:6']]])
    expect(buttons(await linkOf('Otro id de FEB: ANA SEIS'))).toEqual([NO])                           // that one is still hers
  })

  it.each<[string, Omit<LinkDecision, 'reason'>]>([
    ['the ids of FEB written the other way round', { source: 'feb', external: J2, feb: OLD_J2, status: 'rejected' }],
    ['the ids of FEB as they are published', { source: 'feb', external: OLD_J2, feb: J2, status: 'rejected' }],
  ])('what is decided already is said, and not asked again: %s', async (_name, decision) => {
    await decide(decision)
    await open(J2)
    const row = await linkOf(/^Otro id de FEB/)
    await waitFor(() => expect(buttons(row)).toEqual(['Deshacer']))
    expect(row).toHaveTextContent(NO)
    await press(row, 'Deshacer')
    await waitFor(() => expect(buttons(row)).toEqual([NO]))
    expect(await file()).toEqual([])
  })

  it('a decision taken on another id of the person counts here too, as in the pipeline (#1407)', async () => {
    serveLinks(link({}), link({ source: 'feb', external: 'feb:5' }))
    await decide({ source: 'fbcyl', external: ANA_FBCYL, feb: 'feb:5', status: 'rejected' })
    await open(ANA)
    const row = await linkOf(/^FBCYL/)
    await waitFor(() => expect(buttons(row)).toEqual(['Deshacer']))
  })

  it('a link that the staff decided is said to be theirs and is taken back here; until it is published again, it can be given back', async () => {
    serveLinks(link({ method: 'staff', shared: [] }))
    await decide({ source: 'fbcyl', external: ANA_FBCYL, feb: ANA, status: 'linked' })
    await open(ANA)
    const row = await linkOf(/^FBCYL/)
    expect(row).toHaveTextContent('Por qué se enlazó: lo decidió el administrador del proyecto.')
    expect(await undoIn(row)).toBeInTheDocument()
    expect(row).toHaveTextContent('Es esta persona')
    await press(row, 'Deshacer')
    await waitFor(() => expect(buttons(row)).toEqual(['Es esta persona', NO]))
    expect(await file()).toEqual([])
  })

  it('a double click does not take the decision back: «Deshacer» appears under the pointer and the second click is not for it', async () => {
    await open(ANA)
    const row = await linkOf(/^FBCYL/)
    await waitFor(() => expect(buttons(row)).toEqual([NO]))
    await press(row, NO)
    fireEvent.click(await undoIn(row), { detail: 2 })
    await soon()
    expect([browser.writes, buttons(row)]).toEqual([['POST'], ['Deshacer']])
  })

  it('are not in what the PDF and the picture of the profile show: those go to other people', async () => {
    await open(ANA)
    const mine = await card()
    expect(printed.ref?.current).toContainElement(screen.getByRole('heading', { level: 1 }))
    expect(printed.ref?.current).not.toContainElement(mine)
  })
})

describe('who sees the links of a profile (#1413)', () => {
  it.each(['nobody', 'lector', 'analista', 'admin'] as const)('not %s of a club: neither the card, nor its place at the top, nor the file is asked for', async role => {
    browser.cookie = ''
    if (role !== 'nobody') {
      const club = await w.store.createClub('Club A')
      await w.store.invite(club.id, 'ana@gmail.com', role, w.clock.now - 10)
      browser.cookie = (await w.signIn({ sub: 'g-ana', email: 'ana@gmail.com' })).cookie!
    }
    await open(ANA)
    await soon()
    expect(screen.queryByText(TITLE)).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Enlaces' })).not.toBeInTheDocument()
    expect(host.requested).not.toContain(linksFile())
  })

  it.each([['the links', false], ['that they could not be read', true]])('not the administrator any more when the session ends with the page open, although it has read %s (review of #1419)', async (_name, broken) => {
    if (broken) host.override[linksFile()] = null
    const client = await open(ANA)
    await card()
    browser.cookie = ''
    await act(() => client.invalidateQueries({ queryKey: ['talent-session'] }))                        // the page asks again who is there, as it does when one comes back to it after a while
    await waitFor(() => expect(screen.queryByText(TITLE)).not.toBeInTheDocument())
    expect(screen.queryByRole('link', { name: 'Enlaces' })).not.toBeInTheDocument()
  })

  it('there is no card for a person nobody is linked to, nor in a publication from before the links', async () => {
    await open(J1)
    await waitFor(() => expect(host.requested).toContain(linksFile()))
    await soon()
    expect(screen.queryByText(TITLE)).not.toBeInTheDocument()
  })

  it('nor in a publication that has no links (one from before them)', async () => {
    host.override['index.json'] = JSON.stringify({ ...JSON.parse(readTalent('index.json')), links: undefined })
    await open(ANA)
    await soon()
    expect(screen.queryByText(TITLE)).not.toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})

describe('when something of the links cannot be had (#1413)', () => {
  it('the file: the card says so instead of passing for a person with no links, and asks again', async () => {
    host.override[linksFile()] = null
    await open(ANA)
    expect(within(await card()).getByRole('alert')).toHaveTextContent('No se han podido cargar los enlaces de esta ficha.')
    await soon()
    expect(host.requested.filter(f => f === linksFile())).toHaveLength(2)                             // once more, with the manifest read again; a card that asked for it itself would never stop
    delete host.override[linksFile()]
    await press(await card(), 'Reintentar')
    expect(await linkOf(/^FBCYL/)).toBeInTheDocument()
    expect(within(await card()).queryByRole('alert')).not.toBeInTheDocument()
  })

  it('what is decided already: the links are read, but nobody decides without knowing it', async () => {
    browser.answer = (method, url) => (method === 'GET' && url === LIST ? new Response('x', { status: 500 }) : null)
    await open(ANA)
    const row = await linkOf(/^FBCYL/)
    expect(await within(await card()).findByRole('alert')).toHaveTextContent(/lo ya decidido, y sin eso no se puede decidir/)
    expect(buttons(row)).toEqual([])
    browser.answer = () => null
    await press(await card(), 'Reintentar')
    await waitFor(() => expect(buttons(row)).toEqual([NO]))
  })

  it('the answer to a decision: it says it was not saved and it can be pressed again', async () => {
    await open(ANA)
    const row = await linkOf(/^FBCYL/)
    await waitFor(() => expect(buttons(row)).toEqual([NO]))
    browser.answer = method => (method === 'POST' ? new Response('x', { status: 500 }) : null)
    await press(row, NO)
    expect(await within(row).findByRole('alert')).toHaveTextContent(/no se ha podido guardar/i)
    expect(buttons(row)).toEqual([NO])
  })
})
