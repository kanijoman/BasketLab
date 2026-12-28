// The clubs with access to Talent (#1395): the administrator of the project opens one by inviting its first administrator, who from then on gives access to their own people (`MembersPage`). Here a club is how many
// people it has and the invitations to administer it, never who is in it.
import { Building2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import Badge from '@/components/ui/Badge'
import Button from '@/components/ui/Button'
import Card from '@/components/ui/Card'
import EmptyState from '@/components/ui/EmptyState'
import { Field, Input } from '@/components/ui/Field'
import PageHeader from '@/components/ui/PageHeader'
import Spinner from '@/components/ui/Spinner'
import Invitations, { EMAIL_HINT, EXISTS_ALREADY, NO_EMAIL } from './Invitations'
import StaffPage, { LoadFailed } from './StaffPage'
import { canModerate } from './talentSession'
import { problemOf, useClubs, useInviteAdmin, useOpenClub, useWithdrawAdmin, type Club } from './useClubs'

const Problem = ({ text }: { text: string | null }) => (text ? <p role="alert" className="text-sm text-bad-text">{text}</p> : null)

function OpenClub({ onOpened }: { onOpened: (invitationId: string) => void }) {
  const open = useOpenClub()
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const send = (e: FormEvent) => {
    e.preventDefault()
    open.mutate({ name, adminEmail: email }, { onSuccess: made => { setName(''); setEmail(''); onOpened(made.invitation.id) } })
  }
  return (
    <Card title="Dar de alta un club">
      <form onSubmit={send} className="space-y-3">
        <div className="grid items-start gap-3 sm:grid-cols-2">
          <Field label="Nombre del club" hint="Lo verá su gente en la cabecera de Talent."><Input required maxLength={100} autoComplete="off" value={name} onChange={e => setName(e.target.value)} /></Field>
          <Field label="Correo de su primer administrador" hint={EMAIL_HINT}><Input type="email" required autoComplete="off" value={email} onChange={e => setEmail(e.target.value)} /></Field>
        </div>
        <Button type="submit" loading={open.isPending}>Dar de alta</Button>
        <Problem text={problemOf(open.error, 'Ya hay un club con ese nombre.', 'Revisa el nombre del club y el correo: alguno no es válido.')} />
      </form>
    </Card>
  )
}

/** Who is in, in words. */
function peopleOf({ members, admins, access }: Club): string {
  if (members === 0) return access ? 'Nadie dentro por ahora' : 'Nadie dentro ni invitado'
  return `${members} ${members === 1 ? 'persona' : 'personas'}, ${admins} ${admins === 1 ? 'administra' : 'administran'} el club`
}

function ClubRow({ club, fresh, onInvited }: { club: Club; fresh: string | null; onInvited: (invitationId: string) => void }) {
  const [invite, withdraw] = [useInviteAdmin(club.id), useWithdrawAdmin(club.id)]
  const [asking, setAsking] = useState(false)
  const [email, setEmail] = useState('')
  const send = (to: string) => { withdraw.reset(); invite.mutate(to, { onSuccess: made => { setAsking(false); setEmail(''); onInvited(made.id) } }) }
  return (
    <li className="card space-y-3 p-4">
      <div className="flex flex-wrap items-start gap-x-3 gap-y-2">
        <div className="min-w-[12rem] flex-1">
          <h3 className="break-words text-sm font-semibold text-ink">{club.name}</h3>
          <p className="flex flex-wrap items-center gap-2 text-sm text-ink-muted">{peopleOf(club)}{!club.access && <Badge tone="warn">Sin acceso</Badge>}</p>
        </div>
        {!asking && <Button size="sm" variant="ghost" aria-label={`Invitar a un administrador de ${club.name}`} onClick={() => setAsking(true)}>Invitar a un administrador</Button>}
      </div>
      {asking && (
        <form onSubmit={e => { e.preventDefault(); send(email) }} className="space-y-2">
          <Field label="Correo del administrador" hint={EMAIL_HINT}><Input autoFocus type="email" required autoComplete="off" value={email} onChange={e => setEmail(e.target.value)} /></Field>
          <div className="flex gap-2"><Button size="sm" type="submit" loading={invite.isPending}>Invitar</Button><Button size="sm" variant="ghost" onClick={() => { setAsking(false); invite.reset() }}>Cancelar</Button></div>
        </form>
      )}
      <Problem text={problemOf(invite.error ?? withdraw.error, EXISTS_ALREADY)} />
      {club.invitations.length > 0 && (
        <Invitations invitations={club.invitations} clubName={club.name} fresh={fresh} busy={invite.isPending || withdraw.isPending} onRenew={i => send(i.email)} onWithdraw={i => { invite.reset(); withdraw.mutate(i.id) }} />
      )}
    </li>
  )
}

function Clubs() {
  const clubs = useClubs()
  const [fresh, setFresh] = useState<string | null>(null)
  return (
    <div className="mx-auto w-full max-w-4xl space-y-6 p-4 sm:p-6">
      <PageHeader title="Clubes" subtitle="Quién tiene acceso a Talent. Cada club gestiona a su gente: tú solo invitas a quien lo administra." />
      <OpenClub onOpened={setFresh} />
      {clubs.isLoading && <div className="flex justify-center p-8"><Spinner size="lg" label="Cargando los clubes" /></div>}
      {clubs.isError && <LoadFailed what="No se han podido cargar los clubes." busy={clubs.isFetching} onRetry={() => void clubs.refetch()} />}
      {clubs.data?.length === 0 && <EmptyState icon={Building2} title="Todavía no hay ningún club" description="Da de alta el primero con el formulario de arriba." />}
      {clubs.data && clubs.data.length > 0 && (
        <section aria-labelledby="clubs-title" className="space-y-3">
          <div className="space-y-1">
            <h2 id="clubs-title" className="text-lg font-semibold">Clubes dados de alta</h2>
            <p className="text-sm text-ink-muted">{NO_EMAIL}</p>
            <p className="text-sm text-ink-muted">Un club nuevo lee los datos desde la siguiente publicación, cada mañana. Para no esperar, lanza «Talent staff data» en GitHub Actions.</p>
          </div>
          <ul className="space-y-3">{clubs.data.map(club => <ClubRow key={club.id} club={club} fresh={fresh} onInvited={setFresh} />)}</ul>
        </section>
      )}
    </div>
  )
}

export default function ClubsPage() {
  return <StaffPage title="Clubes" who="quien administra el proyecto" allowed={canModerate}>{() => <Clubs />}</StaffPage>
}
