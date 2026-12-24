// The competition rows of the players of a page, opened only where they play (#881, #1319): the comparator and the candidates share it. A FEB person has his FEB competitions and the FBCYL ones linked to him
// (`identities`); only the competitions that hold the people are opened, and all of them only while `searching` (the staff types a name to add one). `people` are the ones of `ids` as the publication knows them.
import { useEffect, useMemo, useState } from 'react'
import { useQueries, useQuery } from '@tanstack/react-query'
import { sourceOfPerson } from '@/lib/sources'
import { loadCompetitionRows, loadIdentities, loadPersonCompetitions, loadTalentCompetitions } from './data'
import { toSearchRow } from './search'

export function usePersonRows(ids: string[], searching = false) {
  const manifest = useQuery({ queryKey: ['talent-competitions'], queryFn: loadTalentCompetitions })
  const identities = useQuery({ queryKey: ['talent-identities'], queryFn: loadIdentities })
  const people = useMemo(() => [...new Set(ids.map(id => identities.data?.links[id] ?? id))], [ids, identities.data])          // a FBCYL player linked to a FEB one, or an id FEB no longer uses (#1407), is the person
  const where = useQueries({ queries: people.map(id => ({ queryKey: ['talent-person-competitions', id], queryFn: () => loadPersonCompetitions(id), enabled: !identities.isPending })) })          // once the identities have answered, or failed: without them nobody is linked       // #1141: where each one has rows
  const pending = where.some(q => q.isPending)
  /** The keys of the competitions to open, as a text so that an unchanged answer is an unchanged value (`useQueries` gives a new array on every render). */
  const readyKeys = useMemo(() => {
    const keys = new Set<string>()
    for (const id of people) for (const k of identities.data?.by_feb[id] ?? []) keys.add(k)
    const indexed = where.every(q => Array.isArray(q.data))          // a publication without the index (or one that failed) opens the leagues of the players, as before it
    for (const q of where) for (const k of q.data ?? []) keys.add(k)
    const leagues = new Set(people.map(sourceOfPerson))
    return (manifest.data ?? []).filter(e => (indexed ? keys.has(e.key) : leagues.has(e.league) || keys.has(e.key))).map(e => e.key).join('\u001f')
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [manifest.data, identities.data, people, where.map(q => `${q.status}${q.dataUpdatedAt}`).join()])
  const [settled, setSettled] = useState('')          // the same, the last time the index had answered for everybody
  useEffect(() => { if (!pending) setSettled(readyKeys) }, [pending, readyKeys])
  // nothing more is opened until the index says where they play (not their whole leagues meanwhile) and the players already there do not vanish while the one just added is found; a search looks in everything
  const entries = useMemo(() => {
    const keys = new Set((pending ? settled : readyKeys).split('\u001f'))
    return (manifest.data ?? []).filter(e => searching || keys.has(e.key))
  }, [searching, manifest.data, pending, settled, readyKeys])
  const loaded = useQueries({ queries: entries.map(e => ({ queryKey: ['talent-rows', e.key], queryFn: () => loadCompetitionRows(e.key) })) })
  const rows = useMemo(() => loaded.flatMap((q, i) => (q.data ? q.data.rows.map(r => toSearchRow(entries[i], r)) : [])),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [loaded.map(q => q.dataUpdatedAt).join(), entries])
  return { manifest, identities, people, where, loaded, rows, pending }
}
