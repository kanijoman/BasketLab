import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'
import type { PlayerStat, ShotZoneData } from '@/api/client'
import PlayerPicker from './PlayerPicker'
import ZoneTable from './ZoneTable'

// Issue #1433: the player whose shots are drawn, and the zone highlighted on the court, could only be chosen with the mouse.
const player = { player_id: '7', player_name: 'A. UNO', minutes_per_game: 20, points_per_game: 9, fg2_percentage: 50, fg3_percentage: null } as unknown as PlayerStat
const zone = { zone: 'aro', zone_label: 'Aro', fga: 10, fgm: 6, fg_pct: 60, points: 2, rating: 'good', delta_pp: 3, low_sample: false } as unknown as ShotZoneData

const LISTS = [
  ['the player', 'A. UNO', '7', (chosen: boolean, on: (v: string | null) => void) => <PlayerPicker team="ALFA" players={[player]} loading={false} quartiles={null} selected={chosen ? '7' : ''} onSelect={on} />, ''],
  ['the zone', 'Aro', 'aro', (chosen: boolean, on: (v: string | null) => void) => <ZoneTable zones={[zone]} highlighted={chosen ? 'aro' : null} onHighlight={on} />, null],
] as const

it.each(LISTS)('%s is chosen with the keyboard, says it is, and is let go the same way', async (_name, label, value, list, none) => {
  const user = userEvent.setup()
  const on = vi.fn()
  const { rerender } = render(list(false, on))
  const button = screen.getByRole('button', { name: label, pressed: false })
  button.focus()
  await user.keyboard('{Enter}')
  expect(on.mock.calls).toEqual([[value]])
  rerender(list(true, on))
  expect(screen.getByRole('button', { name: label, pressed: true })).toHaveFocus()
  await user.keyboard(' ')
  expect(on.mock.calls).toEqual([[value], [none]])
})
