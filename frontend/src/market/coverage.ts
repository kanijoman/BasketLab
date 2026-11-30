// What a row of Talent does NOT cover (#1182): an absence is not a zero. Pure text rules; the profile writes them.
import type { TalentRow } from './data'

/** The games of the player left out because the box of his team has no minutes in them (`games_without_minutes`; a publication from before #1182 does not say it). */
export function gamesWithoutMinutesNote(row: Pick<TalentRow, 'games_without_minutes'>): string | null {
  const games = row.games_without_minutes ?? 0
  return games > 0 ? `${games} ${games === 1 ? 'partido sin minutos registrados no cuenta' : 'partidos sin minutos registrados no cuentan'} en PJ ni en las tasas.` : null
}

/** How much of the field goals of the box the shot chart has: `null` when it has all of them (or there are none), the share otherwise (a player with shots and none charted is 0 %, not hidden). */
export function shotCoverage(charted: number, row: Pick<TalentRow, 'p2a' | 'p3a'>): { charted: number; boxed: number; share: number; text: string } | null {
  const boxed = row.p2a + row.p3a
  if (boxed <= 0 || charted >= boxed) return null
  const share = Math.round((100 * charted) / boxed)
  return { charted, boxed, share, text: `La carta de tiro recoge ${charted} de ${boxed} intentos de campo del box (${share} %): el resto no tiene zona o es de partidos sin carta de tiro.` }
}
