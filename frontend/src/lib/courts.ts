// The court of each source (#1223): the lines that change with its rules, in metres from the axis of the basket, the ones `live_core.zones.COURTS` classifies the shots with
// (tests/test_court_geometry.py checks that `courts.json` is the same). The frame, the restricted area and the band of the centre three are common to every source.
import { sourceOf } from '@/webdata/sources'
import courts from './courts.json'

export interface Court {
  /** Half the width of the lane. */
  keyHalfWidth: number
  /** Radius of the three-point arc. */
  threeRadius: number
  /** Distance from the axis to the straight side of the three-point line (the corners). */
  cornerX: number
}

const COURTS: Record<string, Court> = courts
export const FIBA_COURT: Court = COURTS.fiba

/** The court of a competition: the one of its source, FIBA's when it has none of its own (FEB, FBCYL, ACB, EuroLeague, FIBA). */
export function courtOf(collection?: string | null): Court {
  const source = collection ? sourceOf(collection) : null
  return (source && COURTS[source]) || FIBA_COURT
}
