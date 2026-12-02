import { POPULATIONS, talentRule } from '@/lib/populations'
/** What «minutos suficientes» means in Talent (#1010), said once for every place that asks for it (the filter, the badge of a row): the rule of `src/market/profile.py` (`played_enough`). */
export const ENOUGH_MINUTES = talentRule(POPULATIONS.talent)                 // the registry of the populations (#1159), as Python's `profile.eligible` reads it
