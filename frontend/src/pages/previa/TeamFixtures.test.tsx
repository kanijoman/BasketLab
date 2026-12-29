import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { TeamFixture } from '@/forecast/fixtures'
import TeamFixtures from './TeamFixtures'

const RIVAL = 'CLUB BALONCESTO FEMENINO UNIVERSITARIO DE BRAVO'
const fixture = (over: Partial<TeamFixture> = {}) => ({ code: 'm1', round: 12, start: '2026-12-13T18:00:00', live: false, court: 'own', rivalName: RIVAL, ...over }) as TeamFixture

// Issue #1428: the rival with a real name pushed the page sideways at every width (155 px at 768): nothing in the button let it get narrower.
describe('TeamFixtures', () => {
  it('the rival has its whole name, in as many lines as it needs: it is what tells one match from another', () => {
    render(<TeamFixtures fixtures={[fixture()]} selected={null} onSelect={() => {}} />)
    expect(screen.getByText(RIVAL).className).not.toMatch(/truncate|line-clamp/)
  })

  it('choosing one says which, and the chosen one is marked', () => {
    const onSelect = vi.fn()
    render(<TeamFixtures fixtures={[fixture(), fixture({ code: 'm2', round: 13, court: 'rival' })]} selected="m2" onSelect={onSelect} />)
    const [first, second] = screen.getAllByTestId('fixture')
    expect(first).toHaveAttribute('aria-pressed', 'false')
    expect(second).toHaveAttribute('aria-pressed', 'true')
    fireEvent.click(first)
    expect(onSelect).toHaveBeenCalledWith('m1')
  })
})
