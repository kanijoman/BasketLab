// The team of «Mi equipo» remembered in this browser, with its rows and its rotation (C2 #883, #1320): the fit card of the profile and the report of signings share it. Same keys as the search, so nothing is opened twice.
import { useMemo } from 'react'
import { useQuery } from '@tanstack/react-query'
import { loadCompetitionRows, loadEquivalences, loadTalentCompetitions } from './data'
import { nodeOf } from './equivalence'
import { squadOf, teamsOf } from './myTeam'
import { recallTeam } from './myTeamMemory'
import { toSearchRow } from './search'

export function useMyTeam() {
  const chosen = useMemo(recallTeam, [])
  const manifest = useQuery({ queryKey: ['talent-competitions'], queryFn: loadTalentCompetitions })
  const entry = chosen ? manifest.data?.find(e => e.key === chosen.comp) : undefined
  const rows = useQuery({ queryKey: ['talent-rows', chosen?.comp], queryFn: () => loadCompetitionRows(chosen!.comp), enabled: Boolean(entry) })
  const all = useMemo(() => (rows.data && entry ? rows.data.rows.map(r => toSearchRow(entry, r)) : []), [rows.data, entry])
  const team = useMemo(() => teamsOf(all).find(t => t.team_id === chosen?.team), [all, chosen])
  const equivalences = useQuery({ queryKey: ['talent-equivalences'], queryFn: loadEquivalences, retry: false })
  const rotation = useMemo(() => (chosen && team ? squadOf(all, chosen.comp, chosen.team).rotation : []), [all, chosen, team])
  const node = entry ? nodeOf(entry) : null
  return { chosen, entry, team, rotation, node, equivalences, loading: manifest.isLoading || rows.isLoading }
}
