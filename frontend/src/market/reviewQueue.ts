// The identity links as the staff reads them, what `talent-data` publishes as `review` (the queue, #980: `src/market/review_queue.py`) and as `links` (the ones of each profile, #1413: `person_links.py`). Types and the
// words of the pages; nothing here links.

/** Where the player of a link comes from. In `feb` the two are ids of FEB: one person, or two. */
export type ReviewSource = 'fbcyl' | 'fiba' | 'acb' | 'ncaa' | 'feb'

/** A season of a person in a team (#1401). With no competition he was on its roster and never played: that gives him no profile. */
export interface ReviewSeason { season: string; team: string | null; competition: string | null }

export interface ReviewCandidate {
  feb: string
  name: string | null
  birth: string | null
  /** Where he played, the latest first. Absent in a publication from before #1401. */
  trail?: ReviewSeason[]
  /** What the candidate and the player share, besides the name for FBCYL: a club; the surnames for FIBA; the proofs of the rule for NCAA. */
  shared?: string[]
  /** The other FEB ids of the same person (#1370): a decision may have been taken on any of them (#1407). */
  aliases?: string[]
  /** The players of this same source who already are this person. */
  taken_by?: string[]
  /** Only in what is `decided`: the player or the person is no longer in what the rules link, so the pipeline has nobody to apply the decision to. */
  orphan?: boolean
}

export interface ReviewItem {
  external: string
  name: string | null
  birth: string | null
  clubs: string[]
  method: string | null
  trail?: ReviewSeason[]
  candidates: ReviewCandidate[]
}

export interface ReviewQueueDocument {
  format: number
  /** `items` wait; `decided` are the ones the staff decided before the publication, with the persons of its decisions (#1400). */
  sources: Partial<Record<ReviewSource, { items: ReviewItem[]; decided?: ReviewItem[] }>>
}

/** Who the publication says a person of FEB is: a player of another source or another id of FEB, with the rule that says it (`method`) and what the two have in common (`shared`). */
export interface PersonLink extends Omit<ReviewItem, 'candidates'> { source: ReviewSource; shared: string[] }
export interface PersonLinksDocument { format: number; persons: Record<string, PersonLink[]> }

/** The sources in the order the page shows them, with the name a person knows them by. */
export const REVIEW_SOURCES: [ReviewSource, string][] = [['fbcyl', 'FBCYL'], ['fiba', 'FIBA'], ['acb', 'ACB'], ['ncaa', 'NCAA'], ['feb', 'Ids de FEB']]
export const SOURCE_NAME = Object.fromEntries(REVIEW_SOURCES) as Record<ReviewSource, string>

/** What the automatic rule of each source compares: FIBA has the birth, FBCYL only the name and NCAA, with no birth in its games, weighs the country and the age by year of college. */
const METHOD_LABEL: Record<string, string> = {
  'birth+name': 'la fecha de nacimiento y el nombre',
  name: 'solo el nombre',
  'name+origin+age': 'el nombre, el país de origen y la edad',
}
export const ruleOf = (items: ReviewItem[]): string => [...new Set(items.flatMap(i => METHOD_LABEL[i.method ?? ''] ?? []))].join(' · ')

/** What an NCAA candidate shares with the player, as the rule writes it (`identity_link_ncaa._evidence`), in the words of the page; the words of FBCYL (a club) and FIBA (surnames) are shown as they are. */
const SHARED_LABEL: Record<string, string> = { name: 'nombre', country: 'país', age: 'edad', continuity: 'continuidad de temporadas' }
const inWords = (shared: string[]) => shared.map(word => SHARED_LABEL[word] ?? word)
export function sharedText(source: ReviewSource, shared: string[]): string | null {
  if (source === 'fbcyl') return shared.length ? `Club en común: ${shared.join(', ')}` : 'Ningún club en común'
  return shared.length ? `Coincide: ${inWords(shared).join(', ')}` : null
}

const listed = (words: string[]) => [words.slice(0, -1).join(', '), ...words.slice(-1)].filter(Boolean).join(' y ')
const SAME_BIRTH = (shared: string) => `misma fecha de nacimiento y el nombre en común (${shared})`
/** What each rule compared, by source and method: the same method is not the same proof in two sources (FBCYL says no date of birth). */
const WHY: Record<string, (shared: string) => string> = {
  'fbcyl name+club': shared => `mismo nombre y un club en común (${shared})`,
  'fbcyl name+birth': () => 'mismo nombre completo, y su edad encaja con la categoría en la que juega',
  'fbcyl name+partner': shared => `mismo nombre, y sus clubes tienen más jugadores en común (${shared})`,
  'fbcyl name+unique': shared => `mismo nombre, con unos apellidos que no tiene nadie más (${shared})`,
  'fiba birth+name': SAME_BIRTH,
  'acb birth+name': SAME_BIRTH,
  'ncaa name+origin+age': shared => `coinciden ${shared}`,
  'feb name+birth': () => 'mismo nombre completo y misma fecha de nacimiento en FEB',
  'feb name+team': () => 'el mismo nombre, entero o abreviado, en el mismo equipo y la misma temporada',
  'feb kept': () => 'era de esta persona cuando el administrador separó otro de sus ids',
}
/** Why somebody is linked, to go after «Por qué se enlazó:». */
export function whyLinked({ source, method, shared }: Pick<PersonLink, 'source' | 'method' | 'shared'>): string {
  if (method === 'staff') return 'lo decidió el administrador del proyecto'
  return WHY[`${source} ${method}`]?.(listed(inWords(shared))) ?? 'por una regla automática'
}

/** What to call an id of the queue, a player's or a person's: the name, or the id of who has none or is not in it. */
export function namesIn(queue: ReviewQueueDocument | null | undefined): (id: string) => string {
  const cases = Object.values(queue?.sources ?? {}).flatMap(s => [...s.items, ...(s.decided ?? [])])
  const names = new Map(cases.flatMap(c => [[c.external, c.name], ...c.candidates.flatMap(p => [p.feb, ...(p.aliases ?? [])].map(id => [id, p.name]))] as Array<[string, string | null]>))
  return id => names.get(id) ?? id
}

/** By name: two players who share a candidate because they are called the same are together. */
export const byName = (a: ReviewItem, b: ReviewItem): number => (a.name ?? a.external).localeCompare(b.name ?? b.external, 'es') || a.external.localeCompare(b.external)
