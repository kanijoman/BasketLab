// The people of a club (#1395): its administrator says who enters Talent with it, invites, changes roles and removes. The club is the one of the session (the server takes it from there, never from the page).
import { useRef, useState, type FormEvent } from 'react'
import Button from '@/components/ui/Button'
import Card from '@/components/ui/Card'
import { Field, Input, Select } from '@/components/ui/Field'
import PageHeader from '@/components/ui/PageHeader'
import Spinner from '@/components/ui/Spinner'
import Invitations, { EMAIL_HINT, EXISTS_ALREADY, NO_EMAIL } from './Invitations'
import { once } from './staffApi'
import StaffPage, { LoadFailed, type SignedIn } from './StaffPage'
import { canManageClub, ROLE_NAME } from './talentSession'
import { problemOf, useChangeRole, useInvite, usePeople, useRemove, useWithdraw, type Member, type Role } from './useClubs'

const ROLES: Array<{ value: Role; label: string; does: string }> = [
  { value: 'lector', label: ROLE_NAME.lector, does: 'Consulta todos los datos.' },
  { value: 'analista', label: ROLE_NAME.analista, does: 'Consulta todo y propone enlaces entre fichas en «Revisión».' },
  { value: 'admin', label: ROLE_NAME.admin, does: 'Lo mismo que un analista, y gestiona los usuarios del club.' },
]
const nameOf = (m: Member) => m.name ?? m.email
const Problem = ({ text }: { text: string | null }) => (text ? <p role="alert" className="text-sm text-bad-text">{text}</p> : null)

function InviteForm({ onInvited }: { onInvited: (id: string) => void }) {
  const invite = useInvite()
  const [email, setEmail] = useState('')
  const [role, setRole] = useState<Role>('lector')
  const send = (e: FormEvent) => {
    e.preventDefault()
    invite.mutate({ email, role }, { onSuccess: made => { setEmail(''); onInvited(made.id) } })
  }
  return (
    <Card title="Invitar a alguien">
      <form onSubmit={send} className="space-y-3">
        <div className="grid items-start gap-3 sm:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
          <Field label="Correo" hint={EMAIL_HINT}><Input type="email" required autoComplete="off" value={email} onChange={e => setEmail(e.target.value)} /></Field>
          <Field label="Rol" hint={ROLES.find(r => r.value === role)?.does}><Select value={role} onChange={e => setRole(e.target.value as Role)} options={ROLES} /></Field>
        </div>
        <Button type="submit" loading={invite.isPending}>Invitar</Button>
        <Problem text={problemOf(invite.error, EXISTS_ALREADY)} />
      </form>
    </Card>
  )
}

interface RowProps { member: Member; self: boolean; busy: boolean; onRole: (role: Role) => void; onRemove: () => void }

/** A person: the role changes at once; removing asks first, because it takes effect at once too. */
function MemberRow({ member, self, busy, onRole, onRemove }: RowProps) {
  const [asking, setAsking] = useState<boolean | null>(null)                                       // null: not asked yet, so nothing takes the focus when the page opens
  const name = nameOf(member)
  return (
    <li className="space-y-2 py-3 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <div className="min-w-[10rem] flex-1">
          <p className="break-words text-sm font-medium text-ink">{name}</p>
          {member.name && <p className="break-all text-xs text-ink-muted">{member.email}</p>}
        </div>
        {self ? <p className="text-sm text-ink-muted">{ROLE_NAME[member.role]} · tú</p> : (
          <div className="flex items-center gap-2">
            <span className="w-36"><Select aria-label={`Rol de ${name}`} value={member.role} disabled={busy} onChange={e => onRole(e.target.value as Role)} options={ROLES} /></span>
            {!asking && <Button size="sm" variant="ghost" autoFocus={asking === false} disabled={busy} aria-label={`Quitar a ${name}`} onClick={() => setAsking(true)}>Quitar</Button>}
          </div>
        )}
      </div>
      {asking && (
        <div role="group" aria-label={`Quitar a ${name}`} className="flex flex-wrap items-center gap-2 rounded-lg border border-warn/40 bg-warn/5 p-2">
          <p className="min-w-[12rem] flex-1 break-words text-sm text-ink">¿Quitar a {name}? Pierde el acceso al momento y para volver necesitará otra invitación.</p>
          <Button size="sm" variant="danger" loading={busy} onClick={once(onRemove)}>Sí, quitar</Button>
          <Button size="sm" variant="ghost" autoFocus disabled={busy} onClick={() => setAsking(false)}>Cancelar</Button>
        </div>
      )}
    </li>
  )
}

function People({ session }: { session: SignedIn }) {
  const club = session.clubName ?? 'tu club'
  const people = usePeople()
  const [invite, withdraw, changeRole, remove] = [useInvite(), useWithdraw(), useChangeRole(), useRemove()]
  const [fresh, setFresh] = useState<string | null>(null)
  const [gone, setGone] = useState<string | null>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const changes = [invite, withdraw, changeRole, remove]
  const busy = changes.some(c => c.isPending)
  /** Only what the last thing that was done left behind is on the page. */
  const start = (run: () => void) => { changes.forEach(c => c.reset()); setGone(null); run() }
  const removing = (m: Member) => start(() => remove.mutate(m.personId, { onSuccess: () => { setGone(nameOf(m)); heading.current?.focus() } }))
  const failed = problemOf(changes.find(c => c.error)?.error, EXISTS_ALREADY)

  return (
    <div className="mx-auto w-full max-w-4xl space-y-6 p-4 sm:p-6">
      <PageHeader title="Usuarios" subtitle={`Quién entra en Talent con ${club}, cada persona con su cuenta de Google.`} />
      <InviteForm onInvited={id => start(() => setFresh(id))} />
      <Problem text={failed} />
      <p role="status" className={gone ? 'text-sm text-ok-text' : 'sr-only'}>{gone && `${gone} ya no tiene acceso.`}</p>
      {people.isLoading && <div className="flex justify-center p-8"><Spinner size="lg" label="Cargando los usuarios" /></div>}
      {people.isError && <LoadFailed what="No se ha podido cargar quién tiene acceso." busy={people.isFetching} onRetry={() => void people.refetch()} />}
      {people.data && people.data.invitations.length > 0 && (
        <section aria-labelledby="invited-title" className="card space-y-3 p-4">
          <div><h2 id="invited-title" className="text-sm font-semibold text-ink">Invitaciones sin usar</h2><p className="text-sm text-ink-muted">{NO_EMAIL}</p></div>
          <Invitations invitations={people.data.invitations} clubName={club} fresh={fresh} busy={busy}
            onRenew={({ email, role }) => start(() => invite.mutate({ email, role }, { onSuccess: made => setFresh(made.id) }))} onWithdraw={({ id }) => start(() => withdraw.mutate(id))} />
        </section>
      )}
      {people.data && (
        <section aria-labelledby="members-title" className="card space-y-3 p-4">
          <h2 id="members-title" ref={heading} tabIndex={-1} className="text-sm font-semibold text-ink focus:outline-none">Personas con acceso</h2>
          <ul className="divide-y divide-line/60">
            {people.data.members.map(m => (
              <MemberRow key={m.personId} member={m} self={m.personId === session.personId} busy={busy} onRole={role => start(() => changeRole.mutate({ personId: m.personId, role }))} onRemove={() => removing(m)} />
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}

export default function MembersPage() {
  return <StaffPage title="Usuarios" who="quien administra un club" allowed={canManageClub}>{session => <People session={session} />}</StaffPage>
}
