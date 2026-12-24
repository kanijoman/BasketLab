// How the pages of the staff write to `/api/talent` (#980, #1395): what the server did not do is an error with its status, which each page says in its words.
import type { MouseEvent } from 'react'

/** The server did not do it (`status`), or there was no answer (`null`). */
class Refused extends Error {
  constructor(readonly status: number | null) { super(`refused: ${status}`) }
}
export async function request(method: string, url: string, body?: unknown): Promise<Response> {
  const response = await fetch(url, { method, credentials: 'same-origin', headers: { 'content-type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) }).catch(() => null)
  if (!response?.ok) throw new Refused(response?.status ?? null)
  return response
}
export const statusOf = (error: unknown): number | null => (error instanceof Refused ? error.status : null)

export const SESSION_OVER = 'Tu sesión ha caducado. Vuelve a entrar para seguir.'
export const NOT_SAVED = 'No se ha podido guardar. Prueba de nuevo.'

/** For a button that another one replaces when it is pressed: the second click of a double click falls on the new one and is not an answer. */
export const once = (run: () => void) => (e: MouseEvent) => { if (e.detail < 2) run() }
