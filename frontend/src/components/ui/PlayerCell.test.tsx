/// <reference types="node" />
import { readdirSync, readFileSync } from 'node:fs'
import { join, relative } from 'node:path'
import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import DataTable from './DataTable'
import PlayerCell, { PLAYER_COLUMN_SIZE, playerColumn } from './PlayerCell'

// Issue #1428: the name of a player could not break in lines. On a phone its card pushed the page sideways; on a desktop the column cut it with no hint, and with it the label of who has left the team.
const LONG = 'JUGADORA00 DE LOS ANGELES FERNANDEZ DE LA PEZ'

describe('PlayerCell', () => {
  it('has the name in up to two lines, whole in its tooltip', () => {
    render(<PlayerCell name={LONG} />)
    expect(screen.getByTitle(LONG)).toHaveClass('line-clamp-2', 'break-words')
    expect(screen.queryByText('Baja')).toBeNull()
  })

  it('who has left the team keeps the label next to the name, not inside what is cut, with what it means', () => {
    render(<PlayerCell name={LONG} gone />)
    expect(screen.getByTitle(LONG)).toHaveTextContent(new RegExp(`^${LONG}$`))
    expect(screen.getByText('Baja')).toHaveAttribute('title', expect.stringContaining('Ya no está en el equipo'))
  })
})

describe('playerColumn', () => {
  interface Row { player_id: string; player_name: string; pts: number }
  const ROWS: Row[] = [{ player_id: '1', player_name: 'ANA ALFA', pts: 12 }, { player_id: '2', player_name: 'BEA BRAVO', pts: 9 }]

  it('is the player column of every table: its id, its header, its width, and the label of who has left', () => {
    const column = playerColumn<Row>({ left: new Set(['2']) })
    expect(column).toMatchObject({ id: 'player_name', header: 'Jugador', size: PLAYER_COLUMN_SIZE, enableSorting: true })
    render(<DataTable columns={[column, { id: 'pts', accessorKey: 'pts', header: 'PTS' }]} data={ROWS} searchable={false} />)
    expect(screen.getByText('ANA ALFA').parentElement).not.toHaveTextContent('Baja')
    expect(screen.getByText('BEA BRAVO').parentElement).toHaveTextContent('Baja')
  })

  // the guard: a page that writes its own player column again (with its own width, cutting the name) fails here
  it('no page defines its own player column', () => {
    const src = join(__dirname, '..', '..')
    const files = (dir: string): string[] => readdirSync(dir, { withFileTypes: true }).flatMap(e => e.isDirectory()
      ? files(join(dir, e.name)) : /\.tsx?$/.test(e.name) && !/\.test\./.test(e.name) ? [join(dir, e.name)] : [])
    const own = files(src).filter(f => !f.endsWith('PlayerCell.tsx') && /id: 'player_name'/.test(readFileSync(f, 'utf8')))
    expect(own.map(f => relative(src, f).replace(/\\/g, '/'))).toEqual([])
  })
})
