// Helpers of the tests of the auth core (#985): a real RSA key pair and ID tokens signed like Google's (RS256), so that the verifier is tried against what it will receive.
import { fromB64u, toB64u, utf8 } from '../server/auth/base64url'
import type { Jwk } from '../server/auth/idToken'

export interface TestIssuer { kid: string; jwks: Jwk[]; sign: (payload: Record<string, unknown>, header?: Record<string, unknown>) => Promise<string> }

export async function makeIssuer(kid = 'key-1'): Promise<TestIssuer> {
  const pair = await crypto.subtle.generateKey({ name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256' }, true, ['sign', 'verify'])
  const jwk = (await crypto.subtle.exportKey('jwk', pair.publicKey)) as Record<string, string>
  return {
    kid,
    jwks: [{ kty: 'RSA', n: jwk.n, e: jwk.e, kid, alg: 'RS256' }],
    sign: async (payload, header = {}) => {
      const head = toB64u(utf8(JSON.stringify({ alg: 'RS256', typ: 'JWT', kid, ...header })))
      const body = toB64u(utf8(JSON.stringify(payload)))
      const signature = await crypto.subtle.sign('RSASSA-PKCS1-v1_5', pair.privateKey, utf8(`${head}.${body}`))
      return `${head}.${body}.${toB64u(new Uint8Array(signature))}`
    },
  }
}

export const tamper = (token: string): string => {
  const [head, body, signature] = token.split('.')
  const claims = JSON.parse(new TextDecoder().decode(fromB64u(body)))
  return `${head}.${toB64u(utf8(JSON.stringify({ ...claims, sub: 'someone-else' })))}.${signature}`
}
