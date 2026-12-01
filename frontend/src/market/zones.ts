// The shots by zone of a row of Talent (#994), as plain functions over the file of the competition (no React, no network).
//
// Rules: the ten zones of the engine in a fixed order (the same keys and names as the shot chart); a row is a player AND team of a competition (`<person_id>|<team_id>`); the percentage of a zone
// without attempts is NO DATA (null), never a 0 %; the league percentage is the one of ALL the shots of the competition in that zone, so a zone is compared with the same court the player played in.
import type { ShotZoneData } from '@/api/client'
import engineZones from '@/lib/engineZones.json'
import { rateZone } from '@/localdata/shots'
import type { TalentZones } from './data'

const ENGINE = engineZones as Record<string, { label: string; points: number }>
const KEYS = ['restricted_area', 'key_area', 'short_mid_range', 'medium_mid_range', 'long_mid_range', 'left_corner_three', 'left_wing_three', 'center_three', 'right_wing_three', 'right_corner_three'] as const
/** The ten zones of the engine in their fixed order, named as the engine and the court of Analytics name them (`lib/engineZones.json`, #1158). */
export const ZONES = KEYS.map(key => ({ key, label: ENGINE[key].label, points: ENGINE[key].points }))
export const ZONE_KEYS = ZONES.map(z => z.key)

export interface ZoneLine {
  key: string; label: string; points: number; made: number; att: number; pct: number | null; leaguePct: number | null
  /** The quartile of the zone among the players of the competition (#1158: as Analytics rates the teams, `localdata/shots.rateZone`). */
  rating?: ShotZoneData['rating']
}

const pct = (made: number, att: number): number | null => (att > 0 ? (100 * made) / att : null)

/** The ten zones of a player in a team, or null when the file has no shot of him. */
export function zoneLines(zones: TalentZones, personId: string, teamId: string): ZoneLine[] | null {
  const mine = zones.players[`${personId}|${teamId}`]
  if (!mine) return null
  return zones.zones.map((key, i) => {
    const meta = ZONES.find(z => z.key === key)
    const entities = Object.values(zones.players).map((counts): [number, number] => [counts[2 * i] ?? 0, counts[2 * i + 1] ?? 0])
    return { key, label: meta?.label ?? key, points: meta?.points ?? 0, made: mine[2 * i], att: mine[2 * i + 1], pct: pct(mine[2 * i], mine[2 * i + 1]), leaguePct: pct(zones.league[2 * i], zones.league[2 * i + 1]),
      rating: rateZone(mine[2 * i], mine[2 * i + 1], entities).rating }
  })
}

/** Everything he shot: made and attempted. */
export const zoneTotal = (lines: ZoneLine[]): { made: number; att: number } => ({ made: lines.reduce((a, l) => a + l.made, 0), att: lines.reduce((a, l) => a + l.att, 0) })

/** Fewer attempts than this and the zone is drawn as a small sample (a player has far fewer shots per zone than a team: the 30 of the team reports would leave every zone dashed). */
export const LOW_SAMPLE_ATTEMPTS = 10

/** The zones of a player as the court of Analytics (`FibaCourtSVG`) draws them: a bubble per zone with shots, coloured by how it compares with the league. A zone without shots is left out; one without a
 *  league figure is `unknown`, never invented. The lines are not changed. */
export function zoneChart(lines: ZoneLine[]): ShotZoneData[] {
  return lines.filter(l => l.att > 0).map(l => {
    const delta = l.pct !== null && l.leaguePct !== null ? l.pct - l.leaguePct : null
    return {
      zone: l.key, zone_label: l.label, points: l.points, fga: l.att, fgm: l.made, fg_pct: l.pct ?? 0, league_pct: l.leaguePct, delta_pp: delta,
      rating: delta === null ? 'unknown' : (l.rating ?? 'unknown'), low_sample: l.att < LOW_SAMPLE_ATTEMPTS,
    }
  })
}
