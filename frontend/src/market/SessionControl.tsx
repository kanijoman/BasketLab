/**
 * The session of the staff in the header of Talent (#988, epic #1360): «Entrar» when there is none, the club and the role with «Salir» when there is one. It enables writing and, once the open key is no longer
 * published, reading (#1375, `AccessGate`). It draws NOTHING when the routes of the server are not there (a host with no functions or no configuration answers 404 or the page itself): nobody sees a button that
 * cannot work. «Salir» loads the page again: the key of the club and the data it opened live in the memory of the page and go with it.
 */
import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import Button from '@/components/ui/Button'
import { TONE_PANEL, type Tone } from '@/components/ui/tone'
import { isRehearsing } from './data'
import { useTalentSession } from './talentSession'

/** How long «Salir» waits for the server (ms) before the page is loaded again anyway. */
const LEAVE_WAIT = 3000

export default function SessionControl({ go = (url: string) => window.location.assign(url) }: { go?: (url: string) => void }) {
  const data = useTalentSession()
  const [leaving, setLeaving] = useState(false)
  if (!data || data.status === 'unavailable') return null
  const leave = async () => {
    setLeaving(true)
    // `keepalive`: a server that answers late still closes the session, although the page that asked is gone
    const closed = fetch('/api/talent/logout', { method: 'POST', credentials: 'same-origin', keepalive: true }).catch(() => undefined)
    await Promise.race([closed, new Promise(resolve => setTimeout(resolve, LEAVE_WAIT))])
    go(window.location.pathname + window.location.search)
  }
  if (data.status === 'anonymous') return <Button size="sm" variant="secondary" onClick={() => go('/api/talent/login')}>Entrar</Button>
  return (
    <div className="flex items-center gap-2">
      <span className="max-w-[5.5rem] truncate text-xs text-ink-muted sm:max-w-[16rem]">{data.status === 'in' ? data.label : 'Sin acceso'}</span>
      <Button size="sm" variant="ghost" loading={leaving} onClick={leave}>Salir</Button>
    </div>
  )
}

interface Notice { tone: Tone; text: string }
const DENIED: Notice = { tone: 'warn', text: 'Tu cuenta de Google no tiene acceso: pide al administrador de tu club que invite a ese correo. La invitación vale 7 días.' }
const REHEARSAL: Notice = { tone: 'secondary', text: 'Ensayo del cierre: esta pestaña no usa la clave común, solo la clave de tu club. Termina al cerrarla.' }

/** What is said under the header: after a denied login the server sends back to `/?acceso=denegado`, and a tab that rehearses the closing (#1376, `./rehearsal`) is not reading as the others do. */
export function AccessNotice() {
  const [params] = useSearchParams()
  const notices = [params.get('acceso') === 'denegado' && DENIED, isRehearsing() && REHEARSAL].filter((n): n is Notice => Boolean(n))
  return <>{notices.map(({ tone, text }) => <p key={text} role="status" className={`mx-4 mt-3 rounded-lg border px-3 py-2 text-sm text-ink ${TONE_PANEL[tone]}`}>{text}</p>)}</>
}
