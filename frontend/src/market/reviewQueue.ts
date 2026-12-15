// The review queue of the identity links (#980), read-only: what `talent-data` publishes as `review` (`src/market/review_queue.py`). Types and the words of the page; nothing here links.

export type ReviewSource = 'fbcyl' | 'fiba' | 'ncaa'

export interface ReviewCandidate {
  feb: string
  name: string | null
  birth: string | null
  team: string | null
  season: string | null
  /** The words the candidate and the player share (a club for FBCYL, the surnames for FIBA). */
  shared: string[]
  /** The other FEB ids of the same person (#1370): the decision the staff proposes acknowledges them. */
  aliases?: string[]
}

export interface ReviewItem {
  external: string
  name: string | null
  birth: string | null
  clubs: string[]
  method: string | null
  candidates: ReviewCandidate[]
}

export interface ReviewQueueDocument {
  format: number
  sources: Partial<Record<ReviewSource, { items: ReviewItem[] }>>
}

/** The sources in the order the page shows them, with the name a person knows them by. */
export const REVIEW_SOURCES: [ReviewSource, string][] = [['fbcyl', 'FBCYL'], ['fiba', 'FIBA'], ['ncaa', 'NCAA']]

/** What the automatic rule saw, in the words of the page: the `review` of a FIBA player has the birth and the name, a FBCYL one only the name (no birth to corroborate). */
export const REVIEW_METHOD_LABEL: Record<string, string> = {
  'birth+name': 'Fecha de nacimiento y nombre',
  name: 'Solo el nombre',
  'name+origin+age': 'Nombre, país de origen y edad',     // NCAA: no birth in its games, so the rule weighs the country and the age by year of college
}

/** What an NCAA candidate shares with the player, as the rule writes it (`identity_link_ncaa._evidence`), in the words of the page; the words of FBCYL (a club) and FIBA (surnames) are shown as they are. */
export const REVIEW_SHARED_LABEL: Record<string, string> = { name: 'nombre', country: 'país', age: 'edad', continuity: 'continuidad de temporadas' }

