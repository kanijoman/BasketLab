// The key a person reads Talent with (#1375). The publication is sealed for one scope and gives its key, in the manifest, wrapped with the one of each reader (``src/market/access.py``): the club of the person or, for
// the administrator of the project, ``proyecto``. That key is not stored anywhere: it is HKDF-SHA256 of the master key of Talent and the name of the scope, the same derivation as ``package_scopes.scope_key``
// (Python), which the publication uses. Web Crypto, no dependencies.
import type { Access } from '../auth/access.js'
import { utf8 } from '../auth/base64url.js'

const SALT = 'basketlab-live-scopes-v1'

/** The 32 bytes of the key of a scope, in base64 (as the ``open_key`` of the manifest). */
export async function scopeKey(master: string, scope: string): Promise<string> {
  const material = await crypto.subtle.importKey('raw', utf8(master), 'HKDF', false, ['deriveBits'])
  const bits = await crypto.subtle.deriveBits({ name: 'HKDF', hash: 'SHA-256', salt: utf8(SALT), info: utf8(scope) }, material, 256)
  return btoa(String.fromCharCode(...new Uint8Array(bits)))
}

/** The scope a person reads with, from what the database says of them now; ``null`` when they have neither a club nor the project. */
export function readerScope(who: Pick<Extract<Access, { status: 200 }>, 'clubId' | 'projectAdmin'>): string | null {
  if (who.projectAdmin) return 'proyecto'
  return who.clubId ? `club:${who.clubId}` : null
}
