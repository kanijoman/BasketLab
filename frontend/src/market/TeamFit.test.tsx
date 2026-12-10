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

  // #1321: the uncertainty is a label, not a loose number
  it('labels the estimate «Estimación poco fiable» when no axis of the verdict holds at the low end of the range', () => {
    const strong = { ...row, eligible: true, pct: { ...row.pct!, pts: 90 } } as SearchRow
    const rotation = Array.from({ length: 5 }, (_, i) => ({ ...row, eligible: true, person_id: `feb:${i + 2}`, pct: { pts: 10, ast: 10, orb: 10, drb: 10, stl: 10, blk: 10, efg: 10, tov: 10 } })) as SearchRow[]
    render(<MemoryRouter><Translation t={{ ...t, row: strong }} fit={fitIn(rotation, strong)} steady={[]} indicative={false} /></MemoryRouter>)
    expect(screen.getByText('Estimación poco fiable')).toBeInTheDocument()
  })

  it('says «Aun en el caso menos favorable» when the verdict holds at the low end', () => {
    const strong = { ...row, eligible: true, pct: { ...row.pct!, pts: 90 } } as SearchRow
    const rotation = Array.from({ length: 5 }, (_, i) => ({ ...row, eligible: true, person_id: `feb:${i + 2}`, pct: { pts: 10, ast: 10, orb: 10, drb: 10, stl: 10, blk: 10, efg: 10, tov: 10 } })) as SearchRow[]
    render(<MemoryRouter><Translation t={{ ...t, row: strong }} fit={fitIn(rotation, strong)} steady={['pts']} indicative={false} /></MemoryRouter>)
    expect(screen.getByText(/Aun en el caso menos favorable/)).toBeInTheDocument()
    expect(screen.queryByText('Estimación poco fiable')).not.toBeInTheDocument()
  })
})
