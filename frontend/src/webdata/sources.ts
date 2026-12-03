// The external sources of the data (ACB, FIBA, NCAA; #884) and which publication holds a competition. The collection of an external competition starts with the exact prefix of its source in capitals
// (`NCAA_D1_2026_SEC`), as `src/utils/collection_utils.source_of` reads it: nothing is asked to find out where it is, and a FEB or FBCYL competition that merely begins with the same letters is not one.
export const EXTERNAL_SOURCES = ['acb', 'euroleague', 'fiba', 'ncaa'] as const
export type ExternalSource = (typeof EXTERNAL_SOURCES)[number]

/** The external source a collection belongs to, or `null` (FEB, FBCYL and anything else). */
export function sourceOf(collection: string): ExternalSource | null {
  const prefix = collection.split('_', 1)[0]
  return EXTERNAL_SOURCES.find(source => source.toUpperCase() === prefix) ?? null
}

/** The sources that say how fresh their data is (#1147): the external ones (`web-data-ext`) and the archive of FEB and FBCYL (`web-data`). */
export type FreshnessSource = ExternalSource | 'feb' | 'fbcyl'

/** The source whose freshness a competition shows: its external source, `fbcyl`, or `feb` (as `sourceLabel`, nothing that is not FBCYL is FEB by default). `null` with no competition at all. */
export function freshnessSourceOf(collection: string): FreshnessSource | null {
  if (!collection) return null
  return sourceOf(collection) ?? (collection.toUpperCase().startsWith('FBCYL') ? 'fbcyl' : 'feb')
}

const SOURCE_LABELS: Record<ExternalSource, string> = { acb: 'ACB', euroleague: 'Euroliga', fiba: 'FIBA', ncaa: 'NCAA' }
const SOURCE_TITLES: Record<ExternalSource, string> = { acb: 'ACB — Liga Endesa', euroleague: 'Euroliga — Competición europea', fiba: 'FIBA — Competiciones internacionales', ncaa: 'NCAA — Baloncesto universitario' }
const isFbcyl = (collection: string) => collection.toUpperCase().startsWith('FBCYL')

/** Where a competition comes from, as a badge: `FBCYL`, the name of its external source (`NCAA`, `FIBA`, `ACB`, `Euroliga`) or `FEB` (#1133: nothing that is not FBCYL is FEB by default). */
export function sourceLabel(collection: string): string {
  const source = sourceOf(collection)
  return source ? SOURCE_LABELS[source] : isFbcyl(collection) ? 'FBCYL' : 'FEB'
}

/** The subtitle of the summary of a competition: its source and what it is. */
export function sourceTitle(collection: string): string {
  const source = sourceOf(collection)
  return source ? SOURCE_TITLES[source] : isFbcyl(collection) ? 'FBCYL — Castilla y León' : 'FEB — Liga Nacional'
}
