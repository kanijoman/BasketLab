// The invitations nobody has used (#1395), for the administrator of a club and the one of the project. Talent sends no email: whoever invites tells the person, so each invitation has its notice ready to copy.
import { Copy } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import Badge from '@/components/ui/Badge'
import Button from '@/components/ui/Button'
import { ROLE_NAME } from './talentSession'
import type { Invitation } from './useClubs'

export const NO_EMAIL = 'Talent no envía ningún correo: copia el aviso y mándaselo tú. Cada invitación vale 7 días.'
export const EMAIL_HINT = 'Se entra con Google: tiene que ser de Gmail, o el del club si su correo lo lleva Google. Uno de Outlook o Yahoo no sirve.'
export const EXISTS_ALREADY = 'Esa persona ya está en el club.'

const day = (sec: number) => new Date(sec * 1000).toLocaleDateString('es-ES', { day: 'numeric', month: 'long' })
/** What the person has to know, ready to send. «antes del» the day it expires: on that day it depends on the hour. */
const noticeOf = (clubName: string, { email, expiresSec }: Invitation) =>
  `Tienes acceso a BasketLab Talent con ${clubName}.\nEntra en ${window.location.origin} antes del ${day(expiresSec)}, pulsa «Entrar» y elige tu cuenta de Google ${email}.`

function CopyNotice({ text, email, fresh }: { text: string; email: string; fresh: boolean }) {
  const [copied, setCopied] = useState<boolean | null>(null)
  const button = useRef<HTMLButtonElement>(null)
  useEffect(() => { if (fresh) button.current?.focus() }, [fresh])                                 // not `autoFocus`: the list may be drawn before it is known which one is the new one
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
    } catch {
      setCopied(false)                                                                            // no permission, or a browser with no clipboard: by hand
    }
  }
  return (
    <>
      <Button size="sm" variant="secondary" icon={Copy} ref={button} aria-label={`Copiar el aviso para ${email}`} onClick={copy}>Copiar aviso</Button>
      <span role="status" className={copied ? 'text-xs text-ok-text' : 'sr-only'}>{copied && 'Aviso copiado'}</span>
      {copied === false && (
        <div role="alert" className="w-full space-y-1 text-xs text-ink-muted">
          <p>No se ha podido copiar. Selecciónalo y cópialo a mano:</p>
          <p className="select-all whitespace-pre-line break-words rounded-lg border border-line bg-surface-raised p-2 text-ink">{text}</p>
        </div>
      )}
    </>
  )
}

interface Props {
  invitations: Invitation[]
  clubName: string
  /** The one just made: its notice is the next thing to do, so it takes the focus. */
  fresh: string | null
  /** Something is being saved. */
  busy: boolean
  onRenew: (invitation: Invitation) => void
  onWithdraw: (invitation: Invitation) => void
}

export default function Invitations({ invitations, clubName, fresh, busy, onRenew, onWithdraw }: Props) {
  return (
    <ul aria-label={`Invitaciones de ${clubName} sin usar`} className="divide-y divide-line/60">
      {invitations.map(invitation => {
        const { id, email, role, expired, expiresSec } = invitation
        return (
          <li key={id} className="space-y-2 py-3 first:pt-0 last:pb-0">
            <div>
              <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm"><span className="min-w-0 break-all font-medium text-ink">{email}</span>{expired && <Badge tone="warn">Caducada</Badge>}</p>
              <p className="text-xs text-ink-muted">{ROLE_NAME[role]} · {expired ? `caducó el ${day(expiresSec)}` : `puede entrar antes del ${day(expiresSec)}`}</p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {expired
                ? <Button size="sm" variant="secondary" disabled={busy} aria-label={`Invitar de nuevo a ${email}`} onClick={() => onRenew(invitation)}>Invitar de nuevo</Button>
                : <CopyNotice text={noticeOf(clubName, invitation)} email={email} fresh={fresh === id} />}
              <Button size="sm" variant="ghost" disabled={busy} aria-label={`Retirar la invitación de ${email}`} onClick={() => onWithdraw(invitation)}>Retirar</Button>
            </div>
          </li>
        )
      })}
    </ul>
  )
}
