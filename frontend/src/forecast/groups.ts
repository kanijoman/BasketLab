// The groups of a calendar (#1233): a FIBA competition publishes the group phase being played in one calendar, each match with its group, and each group is a league of its own (the results
// carried over from the phase before are in it). The simulation plays one group at a time; a calendar of a league has no groups.
import type { Calendar } from '@/webdata/calendar'

/** The groups of the calendar, in order; none for a league. */
export const calendarGroups = (calendar: Calendar): string[] => [...new Set(calendar.matches.flatMap(m => (m.group ? [m.group] : [])))].sort()

/** The group `team` plays in, or `null` (it is not in the calendar, or the calendar has no groups). */
export function groupOf(calendar: Calendar, team: string): string | null {
  return calendar.matches.find(m => m.group && (String(m.home.id) === team || String(m.away.id) === team))?.group ?? null
}

/** The calendar of one group: its matches alone. A calendar with no groups (or no group asked for) is itself. */
export function groupCalendar(calendar: Calendar, group: string | null): Calendar {
  if (!group || !calendarGroups(calendar).length) return calendar
  const matches = calendar.matches.filter(m => m.group === group)
  return { ...calendar, games: matches.length, matches }
}
