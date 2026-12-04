import AxeBuilder from '@axe-core/playwright'
import type { Page } from '@playwright/test'

// The audit of accessibility of the e2e (WCAG 2.0/2.1 A and AA, #197), shared by the web and Talent.
const WCAG = ['wcag2a', 'wcag2aa', 'wcag21aa']

/** Resolves once the page has been still for a few frames: no finite animation running (the fade of `PageTransition`, a transition of colour). The infinite ones
 * (spinners) do not count. Axe run in the middle of the fade measured the h1 at a fraction of its opacity, almost the colour of the background (#1265). */
export async function untilStill(page: Page, frames = 3): Promise<void> {
  await page.evaluate(needed => new Promise<void>(resolve => {
    let still = 0
    const tick = () => {
      const moving = document.getAnimations().some(a => a.playState === 'running' && a.effect?.getComputedTiming().iterations !== Infinity)
      still = moving ? 0 : still + 1
      if (still >= needed) resolve()
      else requestAnimationFrame(tick)
    }
    requestAnimationFrame(tick)
  }), frames)
}

/** The violations of axe on the page at rest. */
export async function axeViolations(page: Page) {
  await untilStill(page)
  return (await new AxeBuilder({ page }).withTags(WCAG).analyze()).violations
}
