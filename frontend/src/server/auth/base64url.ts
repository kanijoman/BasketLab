// base64url (RFC 4648 §5) and UTF-8 helpers for the auth core (#985): server code on Web Crypto, no dependencies.
export type Bytes = Uint8Array<ArrayBuffer>                                                              // what Web Crypto accepts as a BufferSource
export const utf8 = (text: string): Bytes => new TextEncoder().encode(text) as Bytes

export function toB64u(bytes: Uint8Array): string {
  let binary = ''
  for (const byte of bytes) binary += String.fromCharCode(byte)
  return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
}

/** Bytes of a base64url string; throws on anything that is not one (callers turn it into a refusal). */
export function fromB64u(text: string): Bytes {
  if (!/^[A-Za-z0-9_-]*$/.test(text)) throw new Error('not base64url')
  const binary = atob(text.replace(/-/g, '+').replace(/_/g, '/').padEnd(Math.ceil(text.length / 4) * 4, '='))
  return Uint8Array.from(binary, c => c.charCodeAt(0)) as Bytes
}

export const randomB64u = (bytes = 32): string => toB64u(crypto.getRandomValues(new Uint8Array(bytes)))
