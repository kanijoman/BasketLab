// The sources of data, one registry with their capabilities (#1162): `config/sources.json`, which Python reads too (`src/utils/sources.py`). Each source names how its people are identified
// (`feb:10100`) and what it can do; a source that is not in the file is an error, never a guess.
import registry from '@config/sources.json'

export interface Source { label: string; person_prefix: string; can: Record<string, boolean> }

export const SOURCES = registry.sources as Record<string, Source>

const BY_PREFIX = new Map(Object.entries(SOURCES).map(([name, s]) => [s.person_prefix, name]))

/** The id of a person of `source`: `feb:10100`. */
export const personId = (source: string, key: string | number): string => `${SOURCES[source].person_prefix}:${key}`

/** The source a person id belongs to, or null when its prefix is not a known one. */
export function sourceOfPerson(id: string): string | null {
  const at = id.indexOf(':')
  return at < 0 ? null : BY_PREFIX.get(id.slice(0, at)) ?? null
}

export function can(source: string, capability: string): boolean {
  const entry = SOURCES[source]
  if (!entry || !(capability in entry.can)) throw new Error(`unknown source or capability: ${source}.${capability}`)
  return entry.can[capability]
}

/** The leagues Talent publishes. */
export const TALENT_LEAGUES = Object.keys(SOURCES).filter(name => SOURCES[name].can.talent)
