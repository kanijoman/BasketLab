import { createCipheriv, createDecipheriv } from 'node:crypto'
import { gunzipSync } from 'node:zlib'

// The sealed files of the two publications (`web-data`, `talent-data`) with another content (#1400, #1403), shared by the e2e of the web and of Talent: the fixtures have short names and few cases, and a layout that only
// holds with them does not hold with the real ones.

export interface Wrap { scope: string; iv: string; key: string }

const bytes = (base64: string) => Buffer.from(base64, 'base64')
const TAG = 16                                   // AES-256-GCM as the publication writes it: the tag goes after the data
function unlock(key: Buffer, iv: string, sealed: string, scope?: string): Buffer {
  const data = bytes(sealed)
  const cipher = createDecipheriv('aes-256-gcm', key, bytes(iv))
  if (scope) cipher.setAAD(Buffer.from(scope))
  cipher.setAuthTag(data.subarray(-TAG))
  return Buffer.concat([cipher.update(data.subarray(0, -TAG)), cipher.final()])
}

/** The sealed file ``file`` (its text) with what ``change`` makes of the text it keeps, sealed again with its own key: the manifest of the publication opens it as it is. */
export function resealed(file: string, wraps: Wrap[], openKey: string, change: (text: string) => string): string {
  const wrap = wraps.find(w => w.scope === 'abierto')!
  const key = unlock(bytes(openKey), wrap.iv, wrap.key, wrap.scope)
  const { z, ...sealed } = JSON.parse(file)
  const plain = unlock(key, sealed.iv, sealed.ciphertext)
  const cipher = createCipheriv('aes-256-gcm', key, bytes(sealed.iv))
  const data = Buffer.concat([cipher.update(change(String(z ? gunzipSync(plain) : plain))), cipher.final(), cipher.getAuthTag()])
  return JSON.stringify({ ...sealed, ciphertext: data.toString('base64') })
}
