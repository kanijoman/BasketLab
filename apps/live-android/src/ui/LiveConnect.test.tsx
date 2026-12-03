import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import LiveConnect from './LiveConnect'
import type { FeedState } from '../feed/liveFeed'

const NOW = new Date('2026-10-17T18:30:00Z').getTime()
beforeEach(() => { vi.useFakeTimers(); vi.setSystemTime(NOW) })
afterEach(() => vi.useRealTimers())

function view(state: FeedState, over: Partial<Parameters<typeof LiveConnect>[0]> = {}) {
  const onStart = vi.fn()
  const onStop = vi.fn()
  render(<LiveConnect matchCode="2524475" state={state} running={false} onStart={onStart} onStop={onStop} {...over} />)
  return { onStart, onStop }
}

describe('LiveConnect', () => {
  it('offers to connect to the match of the package', () => {
    const { onStart } = view({ kind: 'idle' })
    expect(screen.getByText(/2524475/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: /conectar con feb/i }))
    expect(onStart).toHaveBeenCalledWith('2524475')
  })

  it('asks for the match code when the package does not carry one, and only accepts digits', () => {
    const { onStart } = view({ kind: 'idle' }, { matchCode: null })
    const connect = screen.getByRole('button', { name: /conectar con feb/i })
    expect(connect).toBeDisabled()
    fireEvent.change(screen.getByLabelText(/código del partido/i), { target: { value: 'abc' } })
    expect(connect).toBeDisabled()
    fireEvent.change(screen.getByLabelText(/código del partido/i), { target: { value: ' 2524470 ' } })
    fireEvent.click(connect)
    expect(onStart).toHaveBeenCalledWith('2524470')
  })

  it('shows what the connection is doing in plain words', () => {
    const { rerender } = render(<LiveConnect matchCode="1" state={{ kind: 'connecting' }} running onStart={vi.fn()} onStop={vi.fn()} />)
    expect(screen.getByText(/conectando con feb/i)).toBeTruthy()
    rerender(<LiveConnect matchCode="1" state={{ kind: 'waiting' }} running onStart={vi.fn()} onStop={vi.fn()} />)
    expect(screen.getByText(/esperando el inicio del partido/i)).toBeTruthy()
    rerender(<LiveConnect matchCode="1" state={{ kind: 'finished' }} running={false} onStart={vi.fn()} onStop={vi.fn()} />)
    expect(screen.getByText(/partido finalizado/i)).toBeTruthy()
  })

  it('live: says it is live; the age of the data is next to the score, not here at the bottom of the tab (issue #1175)', () => {
    view({ kind: 'live', lastOkAt: NOW, changedAt: NOW - 12_000 }, { running: true })
    expect(screen.getByText(/^en directo$/i)).toBeTruthy()
    expect(screen.queryByText(/hace 12 s/i)).toBeNull()
  })

  it('a gap says FEB is not answering and that the last state is kept (real 404 of the middle of the match)', () => {
    view({ kind: 'gap', lastOkAt: NOW - 5_000, changedAt: NOW - 70_000, message: 'FEB no responde (BoxScore 404)' }, { running: true })
    expect(screen.getByText(/FEB no responde \(BoxScore 404\)/)).toBeTruthy()
    expect(screen.getByText(/se mantiene el último estado/i)).toBeTruthy()
    expect(screen.getByText(/último dato hace 1 min/i)).toBeTruthy()
  })

  it('while connected the button disconnects', () => {
    const { onStop } = view({ kind: 'live', lastOkAt: NOW, changedAt: NOW }, { running: true })
    expect(screen.queryByRole('button', { name: /conectar con feb/i })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: /desconectar/i }))
    expect(onStop).toHaveBeenCalled()
  })
})


// Issue #446 (PR 3): a match of FBCYL is connected like one of FEB, and nothing on the screen says «FEB» about it: the league is transparent to the staff.
describe('LiveConnect with a match of FBCYL', () => {
  it('offers to connect to FBCYL with the code the federation shows, and connects with the code of the package', () => {
    const { onStart } = view({ kind: 'idle' }, { matchCode: 'fbcyl-149388' })
    expect(screen.getByText(/partido de fbcyl/i)).toBeTruthy()
    expect(screen.getByText('149388')).toBeTruthy()
    expect(screen.queryByText(/FEB/)).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: /conectar con fbcyl/i }))
    expect(onStart).toHaveBeenCalledWith('fbcyl-149388')
  })

  it('says FBCYL, not FEB, in every state of the connection', () => {
    const { rerender } = render(<LiveConnect matchCode="fbcyl-149388" state={{ kind: 'connecting' }} running onStart={vi.fn()} onStop={vi.fn()} />)
    expect(screen.getByText(/conectando con fbcyl/i)).toBeTruthy()
    rerender(<LiveConnect matchCode="fbcyl-149388" state={{ kind: 'gap', lastOkAt: NOW - 5_000, changedAt: NOW - 5_000 }} running onStart={vi.fn()} onStop={vi.fn()} />)
    expect(screen.getByText(/FBCYL no responde/)).toBeTruthy()
    rerender(<LiveConnect matchCode="fbcyl-149388" state={{ kind: 'idle' }} running={false} onStart={vi.fn()} onStop={vi.fn()} />)
    expect(screen.getByText(/conecta con fbcyl cuando empiece/i)).toBeTruthy()
    expect(document.body.textContent).not.toMatch(/FEB/)
  })

  it('a match of FEB keeps saying FEB', () => {
    view({ kind: 'idle' })
    expect(screen.getByText(/partido de feb/i)).toBeTruthy()
    expect(screen.getByRole('button', { name: /conectar con feb/i })).toBeTruthy()
  })
})
