/**
 * The session of the staff in the header of Talent (#988, epic #1360): «Entrar» when there is none, the club and the role with «Salir» when there is one. It enables writing and, once the open key is no longer
 * published, reading (#1375, `AccessGate`). It draws NOTHING when the routes of the server are not there (a host with no functions or no configuration answers 404 or the page itself): nobody sees a button that
 * cannot work. «Salir» loads the page again: the key of the club and the data it opened live in the memory of the page and go with it.
 */
import { useSearchParams } from 'react-router-dom'
import Button from '@/components/ui/Button'
import { TONE_PANEL, type Tone } from '@/components/ui/tone'
import { useTalentSession } from './talentSession'

export default function SessionControl({ go = (url: string) => window.location.assign(url) }: { go?: (url: string) => void }) {
  const data = useTalentSession()
  if (!data || data.status === 'unavailable') return null
  const leave = async () => {
    await fetch('/api/talent/logout', { method: 'POST', credentials: 'same-origin' }).catch(() => undefined)
    go(window.location.pathname + window.location.search)
  }
  if (data.status === 'anonymous') return <Button size="sm" variant="secondary" onClick={() => go('/api/talent/login')}>Entrar</Button>
  return (
    <div className="flex items-center gap-2">
      <span className="max-w-[5.5rem] truncate text-xs text-ink-muted sm:max-w-[16rem]">{data.status === 'in' ? data.label : 'Sin acceso'}</span>
      <Button size="sm" variant="ghost" onClick={leave}>Salir</Button>
    </div>
  )
}

const NOTICES: { access: string; tone: Tone; text: string }[] = [
  { access: 'denegado', tone: 'warn', text: 'Tu cuenta de Google no tiene acceso: pide al administrador de tu club que te envíe una invitación a ese correo.' },
  { access: 'cerrado', tone: 'secondary', text: 'Ensayo del cierre: esta visita no usa la clave común, solo la clave de tu club.' },
]

/** What `?acceso=` says under the header: after a denied login the server sends back to `/?acceso=denegado`; `cerrado` is the rehearsal of the closing (`rehearseClosing`, #1376). */
export function AccessNotice() {
  const [params] = useSearchParams()
  const notice = NOTICES.find(n => n.access === params.get('acceso'))
  if (!notice) return null
  return <p role="status" className={`mx-4 mt-3 rounded-lg border px-3 py-2 text-sm text-ink ${TONE_PANEL[notice.tone]}`}>{notice.text}</p>
}
