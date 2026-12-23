// The key a member of a club reads Talent with (#1375, decision of 23/12/2026). The server gives the key of the club to who has a session (`/api/talent/key`); the grant of the club in the manifest has the key of the
// scope the files are sealed for. It lives in memory while the page is open and is written nowhere: closing the session loads the page again and it is gone. While the open key is published nobody is asked anything.
import { fromBase64, ScopedAccessError, unwrapKey, type ScopeKey } from '@live-package/crypto'
import type { TalentManifest } from './contract.generated'

/** Why a reader cannot open the data: no session, an account of no club, a club the publication does not have yet, or a server that does not answer (or whose key is not the one of the publication). */
export type NoAccess = 'login' | 'no-club' | 'not-published' | 'unavailable'

const MESSAGE: Record<NoAccess, string> = {
  login: 'Entra con tu cuenta de Google para ver los datos.',
  'no-club': 'Tu cuenta no pertenece a ningún club con acceso.',
  'not-published': 'El acceso de tu club llega con la siguiente publicación de los datos.',
  unavailable: 'No se ha podido comprobar tu acceso. Prueba de nuevo en unos minutos.',
}

export class StaffAccessError extends ScopedAccessError {
  constructor(readonly reason: NoAccess) {
    super(MESSAGE[reason])
  }
}

const REFUSED: Record<number, NoAccess> = { 401: 'login', 403: 'no-club' }

async function askKey(): Promise<ScopeKey> {
  let reason: NoAccess = 'unavailable'
  try {
    const response = await fetch('/api/talent/key', { credentials: 'same-origin' })
    if (response.ok) {
      const { scope, key } = (await response.json()) as { scope: string; key: string }
      return { scope, key: fromBase64(key) }
    }
    reason = REFUSED[response.status] ?? 'unavailable'
  } catch {
    /* no network, or a host that answers the page of the app: there is no key */
  }
  throw new StaffAccessError(reason)
}

let asked: Promise<ScopeKey> | null = null

/** Forget the key: the next read asks for it again. */
export const forgetStaffKey = (): void => { asked = null }

/**
 * The keys of the files of this publication the server gives to the reader: none while the open key is published.
 * @throws StaffAccessError they have no way to open them, and why
 */
export async function staffKeys(manifest: TalentManifest): Promise<ScopeKey[]> {
  const { open_key: openKey, scope, grants } = manifest
  if (openKey || !scope) return []
  if (!asked) {
    asked = askKey()
    asked.catch(() => { asked = null })           // a failure is not remembered
  }
  const mine = await asked
  const grant = grants?.find(g => g.scope === mine.scope)
  if (!grant) throw new StaffAccessError('not-published')
  const key = await unwrapKey(grant, mine.key)
  if (!key) {
    forgetStaffKey()                              // nor is a key that opens nothing: the server may have another one the next time (its master key was put right)
    throw new StaffAccessError('unavailable')
  }
  return [{ scope, key }]
}
