import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { fitIn } from './fit'
import { Translation } from './TeamFit'
import type { Translated } from './fitTranslated'
import type { SearchRow } from './search'

const row = { person_id: 'feb:1', name: 'A', full_name: null, team_id: '1', minutes: 900, pct: { pts: 50, ast: 50, orb: 50, drb: 50, stl: 50, blk: 50, efg: 50, tov: 50 } } as unknown as SearchRow
const t: Translated = { row, low: row, seasons: 1, from: 'F|feb|A', to: 'F|feb|B' }

describe('the note about the translated percentiles (#1181)', () => {
  const show = (indicative: boolean) => render(<MemoryRouter><Translation t={t} fit={fitIn([], row)} steady={[]} indicative={indicative} /></MemoryRouter>)

  it('carries the «Orientativo» badge when the equivalences did not hold their validation', () => {
    show(true)
    expect(screen.getByText('Orientativo')).toBeInTheDocument()
  })

  it('has no badge when the model is usable', () => {
    show(false)
    expect(screen.queryByText('Orientativo')).not.toBeInTheDocument()
  })
})
