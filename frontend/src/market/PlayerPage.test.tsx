import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as data from './data'
import { loadCompetitionRows, resetTalentData, setTalentBase } from './data'
import PlayerPage from './PlayerPage'
import { personRows, trajectory } from './player'
import { toSearchRow } from './search'
import { FBCYL_KEY, LF2_KEY, readTalent, serveTalentData, TALENT_BASE } from '@/test/talentDataHost'
import type { WebDataHost } from '@/test/webDataHost'

/** The profile of a player (B4, #880) as the staff reads it, over the REAL publication of the exporter: LF2 2025 (with bio) and FBCYL 2026 (without). */
let host: WebDataHost
beforeEach(() => { localStorage.clear(); resetTalentData(); setTalentBase(TALENT_BASE); host = serveTalentData() })

const open = (personId: string) => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter initialEntries={[`/jugador/${encodeURIComponent(personId)}`]}>
      <Routes><Route path="/jugador/:personId" element={<PlayerPage />} /><Route path="/" element={<p>buscador</p>} /></Routes>
    </MemoryRouter>
  </QueryClientProvider>,
)

const ANA = 'feb:10100'

describe('the profile page', () => {
  it('names the player, says his bio and lists his season with the competition and the team', async () => {
    open(ANA)
    expect(await screen.findByRole('heading', { level: 1, name: /ANA PRUEBA UNO/ })).toBeInTheDocument()
    const trajectory = (await screen.findByRole('heading', { name: /Trayectoria/ })).closest('section')!
    expect(within(trajectory).getByText(/2025\/2026/)).toBeInTheDocument()
    expect(within(trajectory).getByText(/L\.F\.-2/)).toBeInTheDocument()
    expect(screen.getByText(/Altura/)).toBeInTheDocument()
  })

  it('draws the radar of the percentiles of the main row with the numbers beside it (not only a picture)', async () => {
    open(ANA)
    const radar = await screen.findByRole('img', { name: /Perfil de ANA PRUEBA UNO/ })
    expect(radar).toBeInTheDocument()
    const list = screen.getByRole('list', { name: /Percentiles/ })
    expect(within(list).getAllByRole('listitem')).toHaveLength(8)
    expect(within(list).getByText(/Cuidar el balón/)).toBeInTheDocument()
  })

  it('opens only the competitions of the league of the player: a FBCYL one does not download the FEB files', async () => {
    const fbcyl = (await (async () => { setTalentBase(TALENT_BASE); return loadCompetitionRows(FBCYL_KEY) })()).rows.find(r => !r.linked_to)!
    resetTalentData(); host.requested.length = 0
    open(fbcyl.person_id)
    await screen.findByRole('heading', { level: 1 })
    expect(host.requested.some(f => f.includes('players/'))).toBe(true)
    const manifest = JSON.parse(readTalent('index.json'))
    const lf2 = manifest.competitions.find((c: { key: string }) => c.key === LF2_KEY)
    expect(host.requested).not.toContain(lf2.file)
  })

  it('opens only the competitions where the person has rows, not every one of his league (#1141: 129 files, 15.7 MB, for one profile)', async () => {
    const manifest = JSON.parse(readTalent('index.json'))
    const lf2 = manifest.competitions.find((c: { key: string }) => c.key === LF2_KEY)
    const others = ['a', 'b', 'c'].map(n => ({ ...lf2, key: `feb|other-${n}|2025`, competition: `OTRA ${n}`, file: `players/other-${n}.json` }))     // competitions of his league with no row of him: their files do not exist
    host.override['index.json'] = JSON.stringify({ ...manifest, competitions: [...manifest.competitions, ...others] })
    host.requested.length = 0
    open('feb:10100')
    expect(await screen.findByRole('heading', { level: 1, name: /ANA PRUEBA UNO/ })).toBeInTheDocument()
    expect(host.requested.filter(f => f.includes('other-'))).toEqual([])
    expect(screen.queryByText(/No se ha podido abrir/)).not.toBeInTheDocument()
    expect(host.requested.filter(f => f.startsWith('players/persons'))).toHaveLength(1)                 // one shard of the index
  })

  it('opens what it opened before when the publication has no index of persons (one from before #1141)', async () => {
    const manifest = JSON.parse(readTalent('index.json'))
    delete manifest.persons
    host.override['index.json'] = JSON.stringify(manifest)
    open('feb:10100')
    expect(await screen.findByRole('heading', { level: 1, name: /ANA PRUEBA UNO/ })).toBeInTheDocument()
    expect(host.requested.filter(f => f.startsWith('players/persons'))).toEqual([])
  })

  it('a player linked to FBCYL still opens those competitions: the identities say them', async () => {
    open('feb:10100')
    await screen.findByRole('heading', { level: 1, name: /ANA PRUEBA UNO/ })
    const fbcyl = JSON.parse(readTalent('index.json')).competitions.find((c: { key: string }) => c.key === FBCYL_KEY)
    await waitFor(() => expect(host.requested).toContain(fbcyl.file))
  })

  it('an id FEB no longer uses opens the profile of the person: a link somebody saved is still good (#1407)', async () => {
    open('feb:10199')
    expect(await screen.findByRole('heading', { level: 1, name: /J2\. ALPHA/ })).toBeInTheDocument()
  })

  it('does not guess the league of an id with an unknown prefix: no competition is opened for it (#1162)', async () => {
    host.requested.length = 0
    open('nba:1')
    await screen.findByText(/no corresponde a ningún jugador/)
    const files = (JSON.parse(readTalent('index.json')).competitions as { file: string }[]).map(c => c.file)
    expect(host.requested.filter(f => files.includes(f))).toEqual([])
  })

  it('says «Corregido por el staff» next to a field the staff decided, and the usual «de otra ficha» only for what came from another roster (#1027)', async () => {
    const real = data.loadCompetitionRows
    vi.spyOn(data, 'loadCompetitionRows').mockImplementation(async key => {
      const loaded = await real(key)
      return { ...loaded, rows: loaded.rows.map(r => (r.person_id === ANA || r.linked_to === ANA ? { ...r, position: 'Pívot', bio_from: { ...r.bio_from, position: 'staff' } } : r)) }
    })
    open(ANA)
    const label = await screen.findByText('Corregido por el staff')
    expect(label.closest('div')!).toHaveTextContent(/Posición/)
    expect(screen.queryByText('(de otra ficha)', { selector: 'span[title*="staff"]' })).toBeNull()
    expect(screen.getAllByText('Corregido por el staff')).toHaveLength(1)
    vi.restoreAllMocks()
  })

  it('says beside each datum how far it can be trusted, and which ones are missing (#1316)', async () => {
    const real = data.loadCompetitionRows
    vi.spyOn(data, 'loadCompetitionRows').mockImplementation(async key => {
      const loaded = await real(key)
      const trust = { height: 'verified', position: 'declared', birth: 'single' } as const
      return { ...loaded, rows: loaded.rows.map(r => (r.person_id === ANA || r.linked_to === ANA ? { ...r, nationality: null, nationalities: [], bio_trust: trust } : r)) }
    })
    open(ANA)
    const datos = (await screen.findByRole('heading', { name: /Datos personales/ })).closest('section')!
    expect(within(datos).getByText('Verificado en varias fuentes')).toBeInTheDocument()
    expect(within(datos).getByText('Declarada por el club')).toBeInTheDocument()
    expect(within(datos).getByText('Una sola fuente')).toBeInTheDocument()
    expect(within(datos).getByRole('status')).toHaveTextContent('Datos incompletos: nacionalidad')
    vi.restoreAllMocks()
  })

  it('says beside the team that the name was corrected by the staff, and only then (#1027)', async () => {
    const real = data.loadCompetitionRows
    vi.spyOn(data, 'loadCompetitionRows').mockImplementation(async key => {
      const loaded = await real(key)
      return { ...loaded, rows: loaded.rows.map(r => (r.person_id === ANA || r.linked_to === ANA ? { ...r, full_name: 'ANA CORREGIDA POR EL STAFF', bio_from: { ...r.bio_from, full_name: 'staff' } } : r)) }
    })
    open(ANA)
    expect(await screen.findByRole('heading', { level: 1, name: /ANA CORREGIDA POR EL STAFF/ })).toBeInTheDocument()
    expect(screen.getByText(/Nombre corregido por el staff/)).toBeInTheDocument()
    vi.restoreAllMocks()
  })

  it('does not say the name was corrected when nobody did', async () => {
    open(ANA)
    await screen.findByRole('heading', { level: 1, name: /ANA PRUEBA UNO/ })
    expect(screen.queryByText(/Nombre corregido por el staff/)).toBeNull()
  })

  it('says «no data» for what a FBCYL player does not have (no bio) and never a zero', async () => {
    const fbcyl = (await loadCompetitionRows(FBCYL_KEY)).rows.find(r => !r.linked_to)!
    resetTalentData()
    open(fbcyl.person_id)
    expect(await screen.findByText(/Altura/)).toBeInTheDocument()
    expect(screen.getAllByTitle('Sin dato').length).toBeGreaterThan(0)
  })

  it('offers the other rows of the player for the radar and changes it when one is chosen', async () => {
    const manifest = JSON.parse(readTalent('index.json'))
    const lf2 = manifest.competitions.find((c: { key: string }) => c.key === LF2_KEY)
    manifest.competitions.push({ ...lf2, key: 'feb|lf2|2024', season: '2024', season_label: '2024/2025' })
    host.override['index.json'] = JSON.stringify(manifest)
    open(ANA)
    await screen.findByRole('img', { name: /Perfil de ANA PRUEBA UNO/ })
    const choose = screen.getByRole('combobox', { name: /Perfil de/i })
    expect(within(choose).getAllByRole('option').length).toBeGreaterThanOrEqual(2)
    const options = within(choose).getAllByRole('option')
    const other = options[options.length - 1]
    expect(choose).not.toHaveValue((other as HTMLOptionElement).value)                    // it starts on the latest season
    await userEvent.selectOptions(choose, other)
    await waitFor(() => expect(choose).toHaveValue((other as HTMLOptionElement).value))
    expect(screen.getByRole('img', { name: /Perfil de ANA PRUEBA UNO/ })).toBeInTheDocument()
  })

  it('puts the FBCYL trajectory of a linked player in the profile of the FEB person, marked as coming from there (#996)', async () => {
    open(ANA)
    const trajectory = (await screen.findByRole('heading', { name: /Trayectoria/ })).closest('section')!
    expect(await within(trajectory).findByText(/Primera Nacional Femenina/)).toBeInTheDocument()
    expect(within(trajectory).getByText(/L\.F\.-2/)).toBeInTheDocument()
    expect(within(trajectory).getByText('Enlazada de FBCYL')).toBeInTheDocument()
    expect(within(trajectory).getAllByText(/2026/).length).toBeGreaterThan(0)
  })

  it('sends the profile of a linked FBCYL player to the one of her FEB person, and opens the FBCYL files only for who has them linked', async () => {
    const linked = (await loadCompetitionRows(FBCYL_KEY)).rows.find(r => r.linked_to)!
    resetTalentData()
    open(linked.person_id)
    expect(await screen.findByRole('heading', { level: 1, name: /ANA PRUEBA UNO/ })).toBeInTheDocument()
    expect((await screen.findAllByText(/Primera Nacional Femenina/)).length).toBeGreaterThan(0)
    resetTalentData(); host.requested.length = 0
    open('feb:10200')
    await screen.findByRole('heading', { level: 1, name: /BEA PRUEBA DOS/ })
    const manifest = JSON.parse(readTalent('index.json'))
    expect(host.requested).not.toContain(manifest.competitions.find((c: { key: string }) => c.key === FBCYL_KEY).file)
  })

  it('offers the comparator with this player already chosen (#881)', async () => {
    open(ANA)
    await screen.findByRole('heading', { level: 1, name: /ANA PRUEBA UNO/ })
    expect(screen.getByRole('link', { name: /Comparar con otros jugadores/ })).toHaveAttribute('href', '/comparar?j=feb%3A10100')
  })

  it('shows the shots by zone of the row of the profile with the league percentage beside it, and says when the row has no shots (#994)', async () => {
    open('feb:10101')
    const section = (await screen.findByRole('heading', { name: /Zonas de tiro/ })).closest('section')!
    const table = await within(section).findByRole('table', { name: /Tiros por zona/ })
    expect(within(table).getByRole('rowheader', { name: 'Área Restringida' })).toBeInTheDocument()
    expect(within(table).getAllByRole('row')).toHaveLength(1 + 10 + 1)                    // header, ten zones and the total
    expect(within(table).getByRole('columnheader', { name: /% liga/ })).toBeInTheDocument()
    expect(within(section).getByRole('region', { name: /Tabla de zonas de tiro/ })).toHaveAttribute('tabindex', '0')
    expect(section.querySelectorAll('svg [data-zone]').length).toBeGreaterThan(0)          // the court of Analytics with a bubble per zone with shots (#1010)
  })

  it('does not draw a zones table for a player without shots in the file', async () => {
    open('feb:10200')
    const section = (await screen.findByRole('heading', { name: /Zonas de tiro/ })).closest('section')!
    expect(await within(section).findByText(/Sin tiros registrados/)).toBeInTheDocument()
    expect(within(section).queryByRole('table')).not.toBeInTheDocument()
  })

  it('shows the photo FEB publishes for the player next to his name, and the initials of a FBCYL player without a FEB id (#1010)', async () => {
    open(ANA)
    const photo = await screen.findByRole('img', { name: 'ANA PRUEBA UNO' })
    expect(photo).toHaveAttribute('src', 'https://imagenes.feb.es/foto.aspx?c=10100')
  })

  it('shows the photo of the most recent source when it is not the one of FEB: Bea plays for a team of FIBA after her last FEB roster, and her photo comes from the store of images (#1274)', async () => {
    open('feb:10200')
    const photo = await screen.findByRole('img', { name: 'BEA PRUEBA DOS' })
    await waitFor(() => expect(photo.getAttribute('src')).toMatch(/^data:image\/jpeg;base64,/))
    expect(host.requested.some(f => f.includes('imagenes.feb.es'))).toBe(false)
  })

  it('shows initials, not a broken image, for a FBCYL player nobody links (#1010)', async () => {
    const fbcyl = (await loadCompetitionRows(FBCYL_KEY)).rows.find(r => !r.linked_to)!
    resetTalentData()
    open(fbcyl.person_id)
    await screen.findByRole('heading', { level: 1 })
    expect(document.querySelector('img[src*="foto.aspx"]')).toBeNull()
  })

  it('lists the five players most like him in his own competition, with the similarity, the age and a way to compare (#1010)', async () => {
    open('feb:10101')
    const section = (await screen.findByRole('heading', { name: /Jugadores parecidos/ })).closest('section')!
    const list = await within(section).findByRole('list', { name: 'Jugadores parecidos' })
    const items = within(list).getAllByRole('listitem')
    expect(items).toHaveLength(5)
    expect(within(items[0]).getByText(/%/)).toBeInTheDocument()
    expect(within(items[0]).getByRole('link', { name: /Comparar con/ }).getAttribute('href')).toMatch(/^\/comparar\?j=feb%3A10101%2C/)
    expect(within(section).getByText(/Solo se comparan jugadores de la misma competición y temporada/)).toBeInTheDocument()
  })

  it('has a navigation inside the profile with a link to each section, and every link goes to a section that is there (#1010)', async () => {
    open('feb:10101')
    await screen.findByRole('heading', { name: /Zonas de tiro/ })
    const nav = screen.getByRole('navigation', { name: 'En esta ficha' })
    const links = within(nav).getAllByRole('link')
    expect(links.map(l => l.textContent)).toEqual(['Datos personales', 'Trayectoria', 'Perfil', 'Parecidos', 'Encaje', 'En otra competición', 'Zonas de tiro'])
    for (const link of links) {
      const target = document.getElementById(link.getAttribute('href')!.slice(1))
      expect(target, link.textContent!).not.toBeNull()
      expect(target!.tagName).toBe('SECTION')
      expect(within(target!).getByRole('heading', { level: 2 }).textContent!.toLowerCase()).toContain(link.textContent!.toLowerCase())          // the link says what the section is about
    }
  })

  it('can be exported as a PDF or a picture, with no CSV (it is not a table of rows), named after the player (#1010)', async () => {
    open(ANA)
    await screen.findByRole('heading', { level: 1, name: /ANA PRUEBA UNO/ })
    await userEvent.click(screen.getByRole('button', { name: /Exportar/ }))
    expect(screen.getByRole('button', { name: 'PDF' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'PNG' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'CSV' })).not.toBeInTheDocument()
  })

  it('says it when nobody has that id, and offers the way back to the search', async () => {
    open('feb:no-existe')
    expect(await screen.findByText(/No encontramos a este jugador/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Volver al buscador/ })).toHaveAttribute('href', '/')
  })

  it('says it when the publication is not there yet', async () => {
    host.override['index.json'] = null
    open(ANA)
    expect(await screen.findByText(/Aún no hay datos de jugadores publicados/)).toBeInTheDocument()
  })
})

describe('the fit with my team (C2, #883)', () => {
  const choose = (team: string) => localStorage.setItem('talent-my-team', JSON.stringify({ comp: LF2_KEY, team }))

  it('asks to choose the team in «Mi equipo» when none is remembered, with the way there', async () => {
    open(ANA)
    const card = (await screen.findByRole('heading', { name: 'Encaje con tu equipo' })).closest('section')!
    expect(within(card).getByRole('link', { name: /Mi equipo/ })).toHaveAttribute('href', '/mi-equipo')
  })

  it('says the verdict with the team and the squad it was judged on, and that the percentile is the one of his competition', async () => {
    choose('102')
    open(ANA)
    const card = (await screen.findByRole('heading', { name: 'Encaje con tu equipo' })).closest('section')!
    expect(await within(card).findByText(/Equipo:/)).toHaveTextContent(/BRAVO/)
    expect(await within(card).findByText(/Solo destaca en cuidar el balón/)).toBeInTheDocument()
    expect(within(card).getByText(/en su competición/)).toBeInTheDocument()
  })

  it('says he is already in the team when it is his own', async () => {
    choose('101')
    open(ANA)
    const card = (await screen.findByRole('heading', { name: 'Encaje con tu equipo' })).closest('section')!
    expect(await within(card).findByText(/ya está en este equipo/)).toBeInTheDocument()
  })

  it('shows the holes of the team before and after he takes the place of the one he resembles, as a list a screen reader reads', async () => {
    choose('102')
    open(ANA)
    const card = (await screen.findByRole('heading', { name: 'Encaje con tu equipo' })).closest('section')!
    expect(await within(card).findByRole('list', { name: 'Huecos del equipo' })).toBeInTheDocument()
  })

  // #1321: a sporting director reads it without asking: what the figure means, how reliable it is, and how to read the card
  it('has a folded «Cómo leerlo» in the fit card that explains the percentile in plain words and says it is not an order to sign', async () => {
    choose('102')
    open(ANA)
    const card = (await screen.findByRole('heading', { name: 'Encaje con tu equipo' })).closest('section')!
    const help = within(card).getByText('Cómo leerlo').closest('details')!
    expect(help).not.toHaveAttribute('open')
    expect(help).toHaveTextContent(/80 significa que juega mejor que 8 de cada 10 jugadores de su competición/)
    expect(help).toHaveTextContent(/no es una orden de fichar/)
  })

  it('says in the card of equivalences what the range means and has its own «Cómo leerlo»', async () => {
    open(ANA)
    const card = (await screen.findByRole('heading', { name: /En otra competición/ })).closest('section')!
    expect(within(card).getByText('Cómo leerlo').closest('details')).toHaveTextContent(/margen del 80 %/)
    expect(within(card).getByText('Cómo leerlo').closest('details')).toHaveTextContent(/no es una promesa/)
  })

  it('says that the publication has no equivalences yet instead of leaving the card empty', async () => {
    open(ANA)
    const card = (await screen.findByRole('heading', { name: /En otra competición/ })).closest('section')!
    expect(await within(card).findByText(/todavía no tiene equivalencias/)).toBeInTheDocument()
  })
})

// Issue #1182: an absence is not a zero. The profile says what the numbers do not cover: the games of the team whose box has no minutes, and the part of the field goals the shot chart does not have.
describe('the profile says what its figures do not cover (#1182)', () => {
  it('has no warning about minutes when every game of the player is counted', async () => {
    open(ANA)
    await screen.findByRole('heading', { level: 1, name: /ANA PRUEBA UNO/ })
    expect(screen.queryByText(/sin minutos registrados/)).not.toBeInTheDocument()
  })

  it('says how many games were left out when the row has some', async () => {
    const real = data.loadCompetitionRows
    vi.spyOn(data, 'loadCompetitionRows').mockImplementation(async key => {
      const payload = await real(key)
      return { ...payload, rows: payload.rows.map(r => (r.person_id === ANA || r.linked_to === ANA ? { ...r, games_without_minutes: 3 } : r)) }      // his main row is the FBCYL one linked to him
    })
    open(ANA)
    await screen.findByRole('heading', { level: 1, name: /ANA PRUEBA UNO/ })
    expect(await screen.findByText('3 partidos sin minutos registrados no cuentan en PJ ni en las tasas.')).toBeInTheDocument()
    vi.restoreAllMocks()
  })

  it('says how much of the field goals of the box the shot chart covers, only when it does not cover them all', async () => {
    open(ANA)
    const section = (await screen.findByRole('heading', { name: /Zonas de tiro/ })).closest('section')!
    const table = await within(section).findByRole('table', { name: /Tiros por zona/ })
    const charted = Number(within(within(table).getByRole('rowheader', { name: 'Total' }).closest('tr')!).getAllByRole('cell')[1].textContent)
    const entries = (await data.loadTalentCompetitions()).filter(e => e.key === LF2_KEY || e.key === FBCYL_KEY)
    const all = (await Promise.all(entries.map(async e => (await data.loadCompetitionRows(e.key)).rows.map(r => toSearchRow(e, r))))).flat()
    const seasons = trajectory(personRows(all, ANA))
    const shown = seasons[seasons.length - 1].main                                          // the row the profile shows: the main one of his latest season
    const boxed = shown.p2a + shown.p3a
    const note = within(section).queryByText(/La carta de tiro recoge/)
    const says = note ? /recoge (\d+) de (\d+) intentos/.exec(note.textContent!) : null
    if (says) { expect(Number(says[1])).toBe(charted); expect(Number(says[2])).toBe(boxed); expect(charted).toBeLessThan(boxed) }
    else expect(boxed <= charted || boxed === 0).toBe(true)
  })
})
