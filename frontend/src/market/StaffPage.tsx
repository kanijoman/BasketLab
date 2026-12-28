// A page that only some of the staff can use (#1395): the page, or who it is for and, for who has not signed in, the way in. It asks the server for nothing else before knowing it.
import { Lock } from 'lucide-react'
import type { ReactNode } from 'react'
import Button from '@/components/ui/Button'
import EmptyState from '@/components/ui/EmptyState'
import PageHeader from '@/components/ui/PageHeader'
import Spinner from '@/components/ui/Spinner'
import { useTalentSession, type SessionState } from './talentSession'

export type SignedIn = Extract<SessionState, { status: 'in' }>
interface Props {
  title: string
  /** Who the page is for, in words: «quien administra un club». */
  who: string
  allowed: (session: SessionState) => boolean
  children: (session: SignedIn) => ReactNode
  go?: (url: string) => void
}

export default function StaffPage({ title, who, allowed, children, go = url => window.location.assign(url) }: Props) {
  const session = useTalentSession()
  if (!session) return <div className="flex justify-center p-12"><Spinner size="lg" label="Cargando tu sesión" /></div>
  if (session.status === 'in' && allowed(session)) return <>{children(session)}</>
  const noServer = session.status === 'unavailable'
  return (
    <div className="mx-auto w-full max-w-4xl p-4 sm:p-6">
      <PageHeader title={title} />
      <EmptyState
        icon={Lock}
        title={noServer ? 'Esta página no está disponible ahora' : `Solo para ${who}`}
        description={noServer ? 'El servidor de cuentas no responde. Prueba de nuevo en unos minutos.' : session.status === 'anonymous' ? 'Entra con esa cuenta de Google para verla.' : 'Con tu cuenta no se puede gestionar.'}
        action={session.status === 'anonymous' ? <Button onClick={() => go('/api/talent/login')}>Entrar con Google</Button> : undefined}
      />
    </div>
  )
}

/** A list of the page that could not be read. */
export function LoadFailed({ what, busy, onRetry }: { what: string; busy: boolean; onRetry: () => void }) {
  return <p role="alert" className="text-sm text-bad-text">{what} <Button size="sm" variant="ghost" loading={busy} onClick={onRetry}>Reintentar</Button></p>
}
