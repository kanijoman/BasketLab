/** About the app: version, the update of Google Play and diagnostics to attach to an issue (issues #226 and #227). */
import { useState } from 'react'
import markUrl from '@design/brand/live-mark.svg'
import { useTheme, type ThemePreference } from './useTheme'
import { ALERT_MODES, type AlertMode } from './useAlertMode'
import type { AppVersion } from '../about/appInfo'
import { playDiagnostic, playUpdateText, type PlayUpdateState } from '../about/playUpdate'


interface DiagnosticsInput {
  version: AppVersion | null
  userAgent: string
  packageId: string | null
  schemaVersion: number | null
  feed: string | null
  engineVersion?: string | null
  /** Latest events of the session, newest first (issue #309). */
  sessionLog?: string[]
  /** What Google Play answered, in the Play build (issue #1382). */
  playUpdate?: PlayUpdateState | null
}

/** Plain text with what is needed to report a problem; nothing secret (no package contents, no passphrase). */
export function buildDiagnostics(d: DiagnosticsInput): string {
  const v = d.version
  return [
    v ? `BasketLab Live ${v.name}${v.build !== null ? ` (build ${v.build})` : ''}` : 'BasketLab Live (versión desconocida)',
    `Compilada: ${v?.builtAt ?? 'desconocido'}`,
    `Motor: ${d.engineVersion ?? 'desconocido'}`,
    `Dispositivo: ${d.userAgent}`,
    d.packageId ? `Paquete: ${d.packageId} (esquema de paquete ${d.schemaVersion ?? '?'})` : 'Paquete: sin paquete',
    `Conexión: ${d.feed ?? 'sin conexión'}`,
    ...(d.version?.distribution === 'play' ? [playDiagnostic(d.playUpdate ?? null)].filter((line): line is string => line !== null) : []),
    ...(d.sessionLog && d.sessionLog.length ? ['Registro reciente:', ...d.sessionLog.map(line => `- ${line}`)] : []),
  ].join('\n')
}

/** The same notice for the build of Google Play (issue #1043): what Play says, with the button of the step that follows. The caller hides it during a match. */
export function PlayUpdateBanner({ state, onAction }: { state: PlayUpdateState; onAction: () => void }) {
  const said = playUpdateText(state)
  if (!said.text || state.status === 'up_to_date' || state.status === 'unknown') return null
  return (
    <div className="update-banner" role="status" aria-label="Actualización disponible">
      <span>{said.text}</span>
      {said.action && <button type="button" onClick={onAction}>{said.action}</button>}
    </div>
  )
}

/** One discreet line with the versions, always at hand in the match screen. */
export function VersionFooter({ version, engineVersion }: { version: AppVersion | null; engineVersion: string | null }) {
  const app = version && version.name !== 'dev' ? version.name : 'desarrollo'
  return <p className="version-footer">BasketLab Live {app}{engineVersion ? ` · motor ${engineVersion}` : ''}</p>
}

interface Props {
  /** Latest events of the session, newest first: what happened to the match on this device (issue #309). */
  sessionLog?: string[]
  /** Experimental features the staff can switch off on this device (issue #257). */
  experimental?: { winProb: boolean; onWinProb: (on: boolean) => void }
  /** How many alerts the staff wants (issue #130). */
  alertMode?: { mode: AlertMode; onMode: (mode: AlertMode) => void }
  engineVersion?: string | null
  schemaVersion?: number | null
  version: AppVersion | null
  checking: boolean
  onCheck: () => void
  diagnostics: string
  /** The build for Google Play (issue #1043): what Play says and the button of the next step; disabled while a match is on. */
  play?: { state: PlayUpdateState | null; locked: boolean; onAction: () => void }
}

/** The state of the update in the Play build: what Play says, or where the app is updated from while it has not answered. A button that restarts the app waits for the end of a match. */
function PlayStatus({ update }: { update?: Props['play'] }) {
  const said = update?.state ? playUpdateText(update.state) : null
  return (
    <>
      <p className="detail">{said?.text ?? 'Se actualiza desde Google Play.'}</p>
      {update?.state?.status === 'available' && update.state.versionCode !== null && <p className="detail">Build en Google Play: {update.state.versionCode}</p>}
      {said?.action && update?.locked && <p className="detail">Disponible cuando acabe el partido.</p>}
    </>
  )
}

const APPEARANCE: { value: ThemePreference; label: string }[] = [
  { value: 'system', label: 'Sistema' }, { value: 'light', label: 'Claro' }, { value: 'dark', label: 'Oscuro' },
]

export default function AboutPanel({ sessionLog, experimental, alertMode, engineVersion, schemaVersion, version, checking, onCheck, diagnostics, play: playUpdate }: Props) {
  const { preference, setPreference } = useTheme()
  const [note, setNote] = useState<{ text: string; error: boolean } | null>(null)
  const dev = !version || version.name === 'dev'
  const play = version?.distribution === 'play'      // only the Play build updates itself (#830, #1283)

  const copy = async () => {
    try {
      if (!navigator.clipboard) throw new Error('clipboard unavailable')
      await navigator.clipboard.writeText(diagnostics)
      setNote({ text: 'Copiado', error: false })
    } catch {
      setNote({ text: 'No se pudo copiar el diagnóstico', error: true })
    }
  }

  return (
    <section className="panel about-panel" aria-label="Acerca de">
      <img src={markUrl} alt="" width={72} height={72} aria-hidden="true" className="about-logo" />
      <h2>Acerca de</h2>
      <p>
        {dev ? 'BasketLab Live · versión de desarrollo' : `BasketLab Live ${version!.name}${version!.build !== null ? ` · build ${version!.build}` : ''}`}
      </p>
      {version?.builtAt && <p className="detail">Compilada el {version.builtAt.slice(0, 10)}</p>}
      {(engineVersion || schemaVersion) && (
        <p className="detail">
          {[engineVersion && `Motor ${engineVersion}`, schemaVersion && `esquema de paquete ${schemaVersion}`].filter(Boolean).join(' · ')}
        </p>
      )}
      {play && <PlayStatus update={playUpdate} />}
      <div className="about-actions">
        {play && version?.native && playUpdate?.state && playUpdateText(playUpdate.state).action && (
          <button type="button" className="secondary" disabled={playUpdate.locked} onClick={playUpdate.onAction}>{playUpdateText(playUpdate.state).action}</button>
        )}
        {play && version?.native && (
          <button type="button" className="secondary" disabled={checking} onClick={onCheck}>
            {checking ? 'Buscando…' : 'Buscar actualización'}
          </button>
        )}
        <button type="button" className="secondary" onClick={() => void copy()}>Copiar diagnóstico</button>
      </div>
      <fieldset className="appearance" role="radiogroup" aria-label="Apariencia">
        <legend>Apariencia</legend>
        {APPEARANCE.map(option => (
          <label key={option.value}>
            <input type="radio" name="appearance" checked={preference === option.value} onChange={() => setPreference(option.value)} />
            {' '}{option.label}
          </label>
        ))}
      </fieldset>
      {alertMode && (
        <fieldset className="alert-mode" role="radiogroup" aria-label="Modo de alertas">
          <legend>Modo de alertas</legend>
          {ALERT_MODES.map(option => (
            <label key={option.id}>
              <input type="radio" name="alert-mode" checked={alertMode.mode === option.id} onChange={() => alertMode.onMode(option.id)} />
              <span>
                <strong>{option.label}</strong>
                <span className="detail">{option.help}</span>
              </span>
            </label>
          ))}
        </fieldset>
      )}
      {sessionLog && (
        <section className="session-log" aria-label="Registro de la sesión">
          <h3>Registro de la sesión</h3>
          {sessionLog.length === 0 ? <p className="detail">Sin eventos todavía.</p> : (
            <ul className="detail">{sessionLog.map(line => <li key={line}>{line}</li>)}</ul>
          )}
        </section>
      )}
      {experimental && (
        <fieldset className="experimental">
          <legend>Funciones experimentales</legend>
          <label>
            <input type="checkbox" checked={experimental.winProb} onChange={e => experimental.onWinProb(e.target.checked)} />
            {' '}Probabilidad de victoria (experimental)
          </label>
        </fieldset>
      )}
      {note && <p role={note.error ? 'alert' : 'status'} className={note.error ? 'status error' : 'detail'}>{note.text}</p>}
    </section>
  )
}
