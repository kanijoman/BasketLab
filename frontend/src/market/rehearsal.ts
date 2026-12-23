// The rehearsal of the closing of the common key (#1376): the tab that opens `?acceso=cerrado` reads Talent, until it is closed, as if the open key were already gone. The chain it checks leaves the page (signing in goes
// to Google and comes back to `/`, «Salir» loads the page again), so it is remembered in `sessionStorage` (per tab, gone with it), always inside try/catch: blocked storage must not break a page.
import { rehearseClosing } from './data'

const KEY = 'talent-rehearsal'

function remembered(): boolean {
  try { return sessionStorage.getItem(KEY) !== null } catch { return false }
}

/** Called once, when the page starts, with the query of its address. */
export function startRehearsal(search: string): void {
  const asked = new URLSearchParams(search).get('acceso') === 'cerrado'
  if (asked) try { sessionStorage.setItem(KEY, '1') } catch { /* blocked storage: only this page */ }
  if (asked || remembered()) rehearseClosing()
}
