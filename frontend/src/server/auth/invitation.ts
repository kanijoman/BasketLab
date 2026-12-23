// The invitation of a club (#985, invariant 5): it serves only the email it was sent to, for seven days, once. Nobody registers by themselves.
import type { Role } from './access.js'

export const INVITATION_TTL_SECONDS = 7 * 24 * 3600
export interface Invitation { email: string; clubId: string; role: Role; createdSec: number; usedSec?: number | null }
export type Acceptance = { ok: true; clubId: string; role: Role } | { ok: false; reason: 'email' | 'expired' | 'used' }

export function acceptInvitation(invitation: Invitation, identity: { email: string }, nowSec: number): Acceptance {
  if (invitation.usedSec != null) return { ok: false, reason: 'used' }
  if (nowSec >= invitation.createdSec + INVITATION_TTL_SECONDS) return { ok: false, reason: 'expired' }
  if (identity.email.trim().toLowerCase() !== invitation.email.trim().toLowerCase()) return { ok: false, reason: 'email' }
  return { ok: true, clubId: invitation.clubId, role: invitation.role }
}
