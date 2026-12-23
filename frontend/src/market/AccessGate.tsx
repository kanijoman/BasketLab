/** The door of Talent (#1375): the pages, or why this reader cannot open the data and what to do about it. While the open key is published there is no door: the pages are drawn from the first moment and nobody is asked
 *  anything. The publication can be replaced during the visit (`onTalentReset`), and with it who can read it: then it is looked at again. */
import { useEffect, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Lock } from 'lucide-react'
import Button from '@/components/ui/Button'
import EmptyState from '@/components/ui/EmptyState'
import PageHeader from '@/components/ui/PageHeader'
import { onTalentReset, resetTalentData, whyNoAccess } from './data'
import type { NoAccess } from './staffKey'

const TEXT: Record<NoAccess, { title: string; description: string }> = {
  login: { title: 'Entra para ver los datos', description: 'Talent es para los clubes con acceso. Usa la cuenta de Google del correo en el que recibiste la invitación.' },
  'no-club': { title: 'Tu cuenta no tiene acceso', description: 'Esta cuenta de Google no pertenece a ningún club. Pide al administrador de tu club que te envíe una invitación a ese correo.' },
  'not-published': { title: 'Tu club estará listo en unas horas', description: 'Tu cuenta es correcta: el acceso de tu club llega con la siguiente publicación de los datos.' },
  unavailable: { title: 'No se ha podido comprobar tu acceso', description: 'El servidor no ha respondido como se esperaba. Prueba de nuevo en unos minutos.' },
}

export default function AccessGate({ children, go = (url: string) => window.location.assign(url) }: { children: ReactNode; go?: (url: string) => void }) {
  const { data: reason, refetch, isFetching } = useQuery({ queryKey: ['talent-access'], queryFn: whyNoAccess, staleTime: Infinity, retry: false })
  useEffect(() => onTalentReset(() => void refetch()), [refetch])
  if (!reason) return <>{children}</>
  return (
    <div className="mx-auto w-full max-w-7xl p-4 sm:p-6">
      <PageHeader title="Acceso a Talent" />
      <EmptyState
        icon={Lock}
        {...TEXT[reason]}
        action={reason === 'login' ? <Button onClick={() => go('/api/talent/login')}>Entrar con Google</Button>
          : reason === 'unavailable' ? <Button variant="secondary" loading={isFetching} onClick={() => resetTalentData()}>Reintentar</Button> : undefined}
      />
    </div>
  )
}
