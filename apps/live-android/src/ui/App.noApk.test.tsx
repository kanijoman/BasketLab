// #1283: Google Play is the only way the app is distributed. The app never asks the release channel of GitHub for a newer APK and has no link to install one.
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import type { AppUpdateDeps } from './App'
import type { EngineApi } from '../engine/client'

const META = {
  package_id: 'p', schema_version: 1, created_at: '', collection: 'c', season: '2025',
  team: { id: '1', name: 'EQUIPO PROPIO' }, rival: { id: '2', name: 'EQUIPO RIVAL' },
}
const engine = (): EngineApi => ({
  start: vi.fn().mockResolvedValue(META),
  loadReplay: vi.fn().mockResolvedValue({ duration: 100, status: 'FINISHED' }),
  replay: vi.fn(), update: vi.fn(), loadRecording: vi.fn(), playRecording: vi.fn(), report: vi.fn(), beginRecording: vi.fn(), recordGap: vi.fn(), updateStreaming: vi.fn(), updateFbcylFinal: vi.fn(), lastDocument: vi.fn(), recording: vi.fn(), setMode: vi.fn(), dispose: vi.fn(),
})
const loadDemo = () => Promise.resolve({ package: 'PKG', game: 'GAME' })

let requested: string[] = []
beforeEach(() => {
  requested = []
  vi.stubGlobal('fetch', vi.fn(async (url: string) => { requested.push(String(url)); return { ok: true, status: 200, json: async () => ({ v: 1, packages: [] }) } }))
})

const mount = (d: AppUpdateDeps) =>
  render(<App initialTab="partido" engine={engine()} loadDemo={loadDemo} loadManifest={() => Promise.resolve([])} appUpdate={d} />)

describe('no distribution outside Google Play (#1283)', () => {
  it.each([
    ['a debug build of the app', { name: '0.2.0', build: 40, builtAt: null, native: true }],
    ['a browser', { name: 'dev', build: null, builtAt: null, native: false }],
  ])('%s never asks for a published APK, shows no notice and offers nothing to install', async (_name, version) => {
    mount({ getInstalled: async () => version })
    await screen.findByText('EQUIPO PROPIO')
    fireEvent.click(screen.getByRole('tab', { name: 'Acerca de' }))
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Acerca de' })).toBeTruthy())
    expect(requested.filter(url => /live-android-latest|latest\.json|\.apk/i.test(url))).toEqual([])
    expect(screen.queryByRole('status', { name: /actualización/i })).toBeNull()
    expect(screen.queryByRole('button', { name: /descargar e instalar|^actualizar$|buscar actualización/i })).toBeNull()
  })
})
