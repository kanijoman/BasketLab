/**
 * The session of the staff in the header of Talent (#988, epic #1360): «Entrar» when there is none, the club and the role with «Salir» when there is one. Reading stays open and static: this only
 * enables writing. It draws NOTHING when the routes of the server are not there (a host with no functions or no configuration answers 404 or the page itself): nobody sees a button that cannot work.
 */
import { useQueryClient } from '@tanstack/react-query'
import { useSearchParams } from 'react-router-dom'
import Button from '@/components/ui/Button'
import { TONE_PANEL } from '@/components/ui/tone'
import { SESSION_KEY, useTalentSession } from './talentSession'

export default function SessionControl({ go = (url: string) => window.location.assign(url) }: { go?: (url: string) => void }) {
  const client = useQueryClient()
  const data = useTalentSession()
  if (!data || data.status === 'unavailable') return null
  const leave = async () => {
    await fetch('/api/talent/logout', { method: 'POST', credentials: 'same-origin' }).catch(() => undefined)
    await client.invalidateQueries({ queryKey: SESSION_KEY })
  }
  if (data.status === 'anonymous') return <Button size="sm" variant="secondary" onClick={() => go('/api/talent/login')}>Entrar</Button>
  return (
    <div className="flex items-center gap-2">
      <span className="max-w-[5.5rem] truncate text-xs text-ink-muted sm:max-w-[16rem]">{data.status === 'in' ? data.label : 'Sin acceso'}</span>
      <Button size="sm" variant="ghost" onClick={leave}>Salir</Button>
    </div>
  )
}

/** After a denied login the server sends back to `/?acceso=denegado`: say why, once, under the header. */
export function AccessDeniedNotice() {
  const [params] = useSearchParams()
  if (params.get('acceso') !== 'denegado') return null
  return <p role="status" className={`mx-4 mt-3 rounded-lg border px-3 py-2 text-sm text-ink ${TONE_PANEL.warn}`}>Tu cuenta de Google no tiene acceso: pide al administrador de tu club que te envíe una invitación a ese correo.</p>
}
