import { expect, test } from '@playwright/test'
import { axeViolations } from './axe'
import { COLLECTION as C, servePublication } from './publication'

// Issue #197 (U7): accessibility of the key pages, in both themes and on a phone and a desktop (WCAG 2.0/2.1 A and AA: contrast, names of the controls, keyboard
// access to what scrolls). A violation names the rule, the element and the colours: the audit of 28/10/2026 found 197 of them before the fixes.
const PAGES = ['/', '/privacidad', `/${C}`, `/${C}/teams`, `/${C}/players`, `/${C}/shots`, `/${C}/lineups`, `/${C}/report`, `/${C}/team-report`, `/${C}/matches`, `/${C}/comparativas`]

for (const theme of ['light', 'dark'] as const) {
  for (const width of [390, 1280]) {
    test(`no accessibility violations: ${theme}, ${width} px`, async ({ page }) => {
      test.setTimeout(180_000)
      await page.addInitScript(t => localStorage.setItem('basketlab-web-theme', t), theme)
      await servePublication(page)
      await page.setViewportSize({ width, height: 800 })
      const found: string[] = []
      for (const path of PAGES) {
        await page.goto(path)
        await page.waitForLoadState('networkidle')
        const violations = await axeViolations(page)
        for (const v of violations) {
          for (const n of v.nodes.slice(0, 2)) found.push(`${path} · ${v.id} (${v.impact}): ${n.target.join(' ')} — ${(n.any[0]?.message ?? '').slice(0, 120)}`)
        }
      }
      expect(found).toEqual([])
    })
  }
}

test('what a row opens is reached with the keyboard (#1433)', async ({ page }) => {
  await servePublication(page)
  await page.goto(`/${C}/players`)
  await page.getByLabel('Filtrar por equipo').selectOption({ index: 1 })
  const name = page.locator('main tbody tr').first().getByRole('button')
  await name.focus()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(name).toBeFocused()                                                            // it goes back to where it was
})

test('with reduced motion asked for, nothing animates for long (spinners, transitions, page changes)', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto(`/${C}/teams`)
  const longest = await page.evaluate(() => {
    const seconds = (v: string) => Math.max(0, ...v.split(',').map(s => (s.trim().endsWith('ms') ? parseFloat(s) / 1000 : parseFloat(s)) || 0))
    return Math.max(0, ...[...document.querySelectorAll('*')].map(el => {
      const s = getComputedStyle(el)
      return Math.max(seconds(s.animationDuration), seconds(s.transitionDuration))
    }))
  })
  expect(longest).toBeLessThanOrEqual(0.01)
})
