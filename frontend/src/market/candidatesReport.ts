// The pure parts of the report of signings (#1320): what each candidate says, in the same words for every run (no dates or randomness inside; the date of the report is the caller's).
import type { SourceFreshness } from '@/webdata/contract.generated'
import { COVER_PCT, AXES } from './myTeam'
import type { Fit } from './fit'
import { RADAR_AXES } from './player'
import type { SearchRow } from './search'

export const NO_DATA = 'Sin dato'

export interface StatLine { key: string; label: string; /** per 40 minutes, or «Sin dato» */ value: string; /** percentile in his own competition, or null */ pct: number | null }

const PER40: Record<string, (r: NonNullable<SearchRow['per40']>) => number | undefined> = {
  pts: r => r.pts, ast: r => r.ast, orb: r => r.orb, drb: r => r.drb, stl: r => r.stl, blk: r => r.blk,
  tov: r => r.tov,
}

/** The axes of the radar with the per-40 value and the percentile. Where the row has no profile (or the axis has no per-40, like eFG) the value is «Sin dato», never 0. */
export function statLines(row: SearchRow): StatLine[] {
  return RADAR_AXES.map(a => {
    const pct = row.pct?.[a.key] ?? null
    if (!(a.key in PER40)) return { key: a.key, label: a.label, value: row.pct ? '—' : NO_DATA, pct }          // a shooting rate, not a count per 40: only its percentile is shown
    const raw = row.per40 ? PER40[a.key](row.per40) : undefined
    return { key: a.key, label: a.label, value: raw === undefined || raw === null ? NO_DATA : raw.toFixed(1), pct }
  })
}

const labels = (keys: string[]) => keys.map(k => AXES.find(a => a.key === k)?.label.toLowerCase() ?? k).join(', ')

/** The fit with the team of the staff in one plain sentence; `fit` null means there is no team chosen. */
export function fitSentence(fit: Fit | null, team: string | null): string {
  if (!fit || !team) return 'No has elegido tu equipo en «Mi equipo»: no se puede valorar el encaje.'
  if (fit.reason === 'no-profile') return 'Sin encaje: está sin perfil en esta competición.'
  if (fit.reason === 'few-minutes') return 'Sin encaje: no tiene minutos suficientes en esta competición y su perfil sería orientativo.'
  if (fit.reason === 'small-rotation') return `Todavía no se puede decir: la rotación de ${team} tiene pocos jugadores.`
  if (fit.reason === 'in-team') return `Ya está en ${team}.`
  if (fit.verdict === 'complements') return `Complementa a ${team}: le falta ${labels(fit.fills.map(a => a.key))} y él destaca ahí (percentil ${COVER_PCT} o más).`
  if (fit.verdict === 'collides') return `Coincide con lo que ya tiene ${team}: destaca en ${labels(fit.collides.map(c => c.axis.key))}, que ya está cubierto.`
  return `Neutro para ${team}: no destaca en ningún eje (percentil ${COVER_PCT} o más).`
}

const dmy = (stamp: string) => `${stamp.slice(8, 10)}/${stamp.slice(5, 7)}/${stamp.slice(0, 4)}`

/** «FEB 10/12/2026 · FBCYL 09/12/2026»: the day (UTC) of the last good update of each source the publication names. */
export function sourcesLine(freshness: SourceFreshness[]): string {
  const known = freshness.filter(f => f.last_ok).map(f => `${f.source.toUpperCase()} ${dmy(f.last_ok as string)}`)
  return known.length ? known.join(' · ') : 'Fecha de los datos no indicada por la publicación'
}
