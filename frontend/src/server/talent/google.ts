// What the server asks of Google (#987): the exchange of the code for the ID token (with the PKCE verifier and the secret of the client) and the public keys that sign it.
import type { Jwk } from '../auth/idToken.js'

export const TOKEN_ENDPOINT = 'https://oauth2.googleapis.com/token'
export const CERTS_ENDPOINT = 'https://www.googleapis.com/oauth2/v3/certs'

export async function exchangeCode(fetchFn: typeof fetch, client: { clientId: string; clientSecret: string }, redirectUri: string, code: string, verifier: string): Promise<string | null> {
  try {
    const response = await fetchFn(TOKEN_ENDPOINT, {
      method: 'POST',
      headers: { 'content-type': 'application/x-www-form-urlencoded' },
      body: new URLSearchParams({ code, client_id: client.clientId, client_secret: client.clientSecret, redirect_uri: redirectUri, grant_type: 'authorization_code', code_verifier: verifier }).toString(),
    })
    if (!response.ok) return null
    const body = (await response.json()) as { id_token?: unknown }
    return typeof body.id_token === 'string' ? body.id_token : null
  } catch {
    return null
  }
}

export async function googleKeys(fetchFn: typeof fetch): Promise<Jwk[]> {
  try {
    const response = await fetchFn(CERTS_ENDPOINT)
    const body = (await response.json()) as { keys?: Jwk[] }
    return response.ok && Array.isArray(body.keys) ? body.keys : []
  } catch {
    return []
  }
}
