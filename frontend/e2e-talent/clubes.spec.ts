import { expect, test, type Page } from '@playwright/test'
import { axeViolations } from '../e2e/axe'
import { expectToFit } from '../e2e/fit'
import { open, serveTalent, WIDTHS } from './support'

// Who gives access to Talent (#1395): the clubs, for the administrator of the project, and the people of a club, for its administrator. The rest of Talent runs with no server, so here `/api/talent` is a small one in
// memory; what the real one does is in `ClubsPage.test.tsx` and `MembersPage.test.tsx`. Here goes what only a browser knows: the clipboard, where the focus goes, a real double click, and that long names fit.
interface Invitation { id: string; email: string; role: string; expiresSec: number; expired: boolean }
interface Member { personId: string; email: string; name: string | null; role: string }

const CLUB = 'Club Deportivo Baloncesto Femenino Universitario de la Ciudad de Santiago de Compostela y su Comarca'
const EMAIL = 'coordinacion.cantera.y.primer.equipo.temporada2026@baloncestofemeninosantiagodecompostela.example'
const SOON = Date.UTC(2027, 0, 22, 12) / 1000
const invitation = (id: string, over: Partial<Invitation> = {}): Invitation => ({ id, email: `${id}@gmail.com`, role: 'lector', expiresSec: SOON, expired: false, ...over })

async function serveStaff(page: Page, who: 'club' | 'project') {
  const server = {
    writes: [] as string[],
    members: [
      { personId: 'me', email: 'ana@gmail.com', name: 'Ana López', role: 'admin' },
      { personId: 'bea', email: 'bea@gmail.com', name: 'Bea Ruiz', role: 'lector' },
      { personId: 'long', email: EMAIL, name: 'María de los Ángeles Fernández de la Vega-Rodríguez Santamaría', role: 'analista' },
    ] as Member[],
    invitations: [invitation('carla'), invitation('dora', { email: EMAIL, role: 'admin', expired: true })],
    clubs: [
      { id: 'a', name: CLUB, members: 12, admins: 2, access: true, invitations: [invitation('eva', { role: 'admin' }), invitation('fina', { role: 'admin', email: EMAIL, expired: true })] },
      { id: 'b', name: 'Club B', members: 0, admins: 0, access: false, invitations: [] as Invitation[] },
    ],
  }
  const session = who === 'project' ? { personId: 'me', clubId: null, clubName: null, role: null, projectAdmin: true } : { personId: 'me', clubId: 'a', clubName: CLUB, role: 'admin', projectAdmin: false }
  await page.route('**/api/talent/**', route => {
    const [method, path] = [route.request().method(), new URL(route.request().url()).pathname.replace('/api/talent/', '')]
    const [route_, id] = path.split('/')
    if (method !== 'GET') server.writes.push(`${method} ${path}`)
    if (path === 'session') return route.fulfill({ json: session })
    if (path === 'members') return route.fulfill({ json: { members: server.members, invitations: server.invitations } })
    if (path === 'clubs' && method === 'GET') return route.fulfill({ json: { clubs: server.clubs } })
    if (path === 'clubs') {
      const made = invitation('new', { role: 'admin', email: route.request().postDataJSON().adminEmail })
      server.clubs.push({ id: 'z', name: route.request().postDataJSON().name, members: 0, admins: 0, access: true, invitations: [made] })
      return route.fulfill({ status: 201, json: { id: 'z', name: route.request().postDataJSON().name, invitation: made } })
    }
    if (route_ === 'members' && method === 'DELETE') { server.members = server.members.filter(m => m.personId !== id); return route.fulfill({ json: { ok: true } }) }
    return route.fulfill({ status: 404, json: { error: 'not_found' } })
  })
  return server
}

const VIEWS: Array<[string, 'club' | 'project', string, (page: Page) => Promise<void>]> = [
  ['the people of a club, removing one of them', 'club', '/usuarios', async page => {
    await page.getByRole('button', { name: /^Quitar a María/ }).click()
    await expect(page.getByRole('button', { name: 'Sí, quitar' })).toBeVisible()
  }],
  ['the clubs, inviting another administrator', 'project', '/clubes', async page => {
    await page.getByRole('button', { name: 'Invitar a un administrador de Club B' }).click()
    await expect(page.getByRole('textbox', { name: 'Correo del administrador' })).toBeFocused()
  }],
]

for (const [name, who, path, show] of VIEWS) {
  for (const width of WIDTHS) {
    test(`${name}, with long names, fits in ${width} px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 })
      await serveTalent(page)
      await serveStaff(page, who)
      await open(page, path)
      await show(page)
      await expectToFit(page)
    })
  }
  for (const theme of ['light', 'dark'] as const) for (const width of [390, 1280]) {
    test(`no accessibility violations: ${name}, ${theme}, ${width} px`, async ({ page }) => {
      await page.addInitScript(t => localStorage.setItem('basketlab-web-theme', t), theme)
      await page.setViewportSize({ width, height: 800 })
      await serveTalent(page)
      await serveStaff(page, who)
      await open(page, path)
      await show(page)
      expect((await axeViolations(page)).map(v => `${v.id}: ${v.nodes[0]?.target.join(' ')}`)).toEqual([])
    })
  }
}

test('opening a club with the keyboard ends on the notice for its administrator, and copying it leaves it in the clipboard', async ({ page, context }) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write'])
  await serveTalent(page)
  await serveStaff(page, 'project')
  await open(page, '/clubes')
  await page.getByRole('textbox', { name: 'Nombre del club' }).fill('Club Zeta')
  await page.getByRole('textbox', { name: 'Correo de su primer administrador' }).fill('zoe@gmail.com')
  await page.keyboard.press('Enter')
  const copy = page.getByRole('button', { name: 'Copiar el aviso para zoe@gmail.com' })
  await expect(copy).toBeFocused()
  await expect(copy).toBeInViewport()
  await page.keyboard.press('Enter')
  await expect(page.getByText('Aviso copiado')).toBeVisible()
  expect(await page.evaluate(() => navigator.clipboard.readText())).toMatch(/Club Zeta[\s\S]*zoe@gmail\.com/)
})

test('removing somebody takes a second answer, which a real double click does not give', async ({ page }) => {
  await serveTalent(page)
  const server = await serveStaff(page, 'club')
  await open(page, '/usuarios')
  const remove = page.getByRole('button', { name: 'Quitar a Bea Ruiz' })
  await remove.dblclick({ delay: 60 })
  await expect(page.getByRole('button', { name: 'Sí, quitar' })).toBeVisible()
  await page.waitForTimeout(300)
  expect(server.writes).toEqual([])
  await page.getByRole('button', { name: 'Cancelar' }).press('Enter')
  await expect(remove).toBeFocused()
  await remove.press('Enter')
  await page.getByRole('button', { name: 'Sí, quitar' }).click()
  await expect(page.getByText('Bea Ruiz ya no tiene acceso.')).toBeVisible()
  await expect(page.getByRole('heading', { level: 2, name: 'Personas con acceso' })).toBeFocused()
  expect(server.writes).toEqual(['DELETE members/bea'])
})
