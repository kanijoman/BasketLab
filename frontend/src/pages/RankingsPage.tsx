/**
 * RankingsPage — player stat leaderboards.
 *
 * Select a stat category (Básicas / Tiro / Avanzadas) → see ranked list with bar fills.
 * Filters: min minutes, team, player name search.
 * Top 3 global ranks highlighted with medal icons (Trophy/Medal/Award).
 * Filtering by team/player preserves global league rank, not filtered rank.
 * Each row shows the delta relative to the league leader.
 */
import { POPULATIONS, rankingRule } from '@/lib/populations'
import { useEffect, useMemo, useRef, useState } from 'react'
import NoCollection from '@/components/ui/NoCollection'
import NoData from '@/components/ui/NoData'
import { useQuery } from '@tanstack/react-query'
import { Trophy, Medal, Award } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'

import { useCollection } from '@/context/CollectionContext'
import { getPlayerStats, type PlayerStat } from '@/api/client'
import { fmt, fmtPct } from '@/lib/utils'
import { VOLUME, minimumFor, type VolumeKind } from '@/lib/rankingMinimum'
import PageTransition from '@/components/ui/PageTransition'
import PageHeader from '@/components/ui/PageHeader'
import PlayerCell from '@/components/ui/PlayerCell'
import Button from '@/components/ui/Button'
import Tabs from '@/components/ui/Tabs'
import ExportButton from '@/components/ui/ExportButton'
import { Field, Input, Select } from '@/components/ui/Field'

// -- Stat definitions ----------------------------------------------------------

interface StatDef {
  key: keyof PlayerStat
  label: string
  format: (v: number | undefined) => string
  reverse?: boolean   // lower = better
  /** What the statistic is made of: whoever has too little of it does not appear in its ranking (#763). Attempts of its category for the shooting ones, minutes for the rest. */
  volume: VolumeKind
}

interface StatGroup {
  label: string
  stats: StatDef[]
}

const STAT_GROUPS: StatGroup[] = [
  {
    label: 'Básicas',
    stats: [
      { key: 'points_per_game',             label: 'Puntos',      format: v => fmt(v), volume: 'minutes' },
      { key: 'rebounds_per_game',           label: 'Rebotes',     format: v => fmt(v), volume: 'minutes' },
      { key: 'offensive_rebounds_per_game', label: 'Reb. Of.',    format: v => fmt(v), volume: 'minutes' },
      { key: 'defensive_rebounds_per_game', label: 'Reb. Def.',   format: v => fmt(v), volume: 'minutes' },
      { key: 'assists_per_game',            label: 'Asistencias', format: v => fmt(v), volume: 'minutes' },
      { key: 'steals_per_game',             label: 'Robos',       format: v => fmt(v), volume: 'minutes' },
      { key: 'blocks_per_game',             label: 'Tapones',     format: v => fmt(v), volume: 'minutes' },
      { key: 'turnovers_per_game',          label: 'Pérdidas',    format: v => fmt(v), reverse: true, volume: 'minutes' },
      { key: 'fouls_per_game',              label: 'Faltas',      format: v => fmt(v), reverse: true, volume: 'minutes' },
      { key: 'valoracion_per_game',         label: 'Valoración',  format: v => fmt(v), volume: 'minutes' },
      { key: 'pllss_per_game',              label: '+/-',         format: v => fmt(v), volume: 'minutes' },
      { key: 'minutes_per_game',            label: 'Minutos',     format: v => fmt(v), volume: 'minutes' },
    ],
  },
  {
    label: 'Tiro',
    stats: [
      { key: 'fg1_percentage',   label: '% TL',  format: v => fmtPct(v), volume: 'p1a' },
      { key: 'fg2_percentage',   label: '% T2',  format: v => fmtPct(v), volume: 'p2a' },
      { key: 'fg3_percentage',   label: '% T3',  format: v => fmtPct(v), volume: 'p3a' },
      { key: 'efg_percentage',   label: 'eFG%',  format: v => fmtPct(v), volume: 'fga' },
      { key: 'true_shooting',    label: 'TS%',   format: v => fmtPct(v), volume: 'tsa' },
      { key: 'free_throw_rate',  label: 'FTr',   format: v => fmt(v), volume: 'fga' },
      { key: 'three_point_rate', label: '3PAr',  format: v => fmt(v), volume: 'fga' },
    ],
  },
  {
    label: 'Avanzadas',
    stats: [
      { key: 'usage_pct',   label: 'USG%',    format: v => fmtPct(v), volume: 'minutes' },
      { key: 'orating',     label: 'ORtg',    format: v => fmt(v), volume: 'minutes' },
      { key: 'drating',     label: 'DRtg',    format: v => fmt(v), reverse: true, volume: 'minutes' },
      { key: 'net_rtg',     label: 'Net Rtg', format: v => fmt(v), volume: 'minutes' },
      { key: 'ast_pct',     label: 'Ast%',    format: v => fmtPct(v), volume: 'minutes' },
      { key: 'tov_pct_adv', label: 'TO%',     format: v => fmtPct(v), reverse: true, volume: 'minutes' },
      { key: 'stl_pct',     label: 'Stl%',    format: v => fmtPct(v), volume: 'minutes' },
      { key: 'blk_pct',     label: 'Blk%',    format: v => fmtPct(v), volume: 'minutes' },
      { key: 'orb_pct',     label: 'ROF%',    format: v => fmtPct(v), volume: 'minutes' },
      { key: 'drb_pct',     label: 'RDef%',   format: v => fmtPct(v), volume: 'minutes' },
      { key: 'pie',         label: 'PIE',     format: v => fmtPct(v), volume: 'minutes' },
    ],
  },
]

/** The volume behind each statistic of the page, by its key (the rule of the minimum is the same for all: `lib/rankingMinimum.ts`). */
export const STAT_VOLUME_KEYS: Record<string, VolumeKind> = Object.fromEntries(STAT_GROUPS.flatMap(g => g.stats.map(s => [String(s.key), s.volume])))

// -- Medal helpers -------------------------------------------------------------

interface MedalDef { icon: LucideIcon; bg: string; text: string }

const MEDAL: Record<number, MedalDef> = {
  1: { icon: Trophy, bg: 'bg-warn/30', text: 'text-warn' },
  2: { icon: Medal,  bg: 'bg-surface-raised/40',  text: 'text-ink'  },
  3: { icon: Award,  bg: 'bg-warn/30',  text: 'text-warn'  },
}

// -- Component -----------------------------------------------------------------

export default function RankingsPage() {
  const { collection } = useCollection()
  const [groupIdx, setGroupIdx]         = useState(0)
  const [statIdx, setStatIdx]           = useState(0)
  const [minMin, setMinMin]             = useState(0)
  const [minGames, setMinGames]         = useState(3)
  const [teamFilter, setTeamFilter]     = useState('')
  const [playerSearch, setPlayerSearch] = useState('')

  // Reset all filters when the active collection changes
  useEffect(() => {
    setGroupIdx(0)
    setStatIdx(0)
    setMinMin(0)
    setMinGames(3)
    setTeamFilter('')
    setPlayerSearch('')
  }, [collection?.name])

  const { data: rawPlayers = [], isLoading } = useQuery({
    queryKey: ['player-stats', collection?.name],
    queryFn:  () => getPlayerStats(collection!.name),
    enabled:  Boolean(collection),
    staleTime: 5 * 60_000,
  })

  const group       = STAT_GROUPS[groupIdx]
  // Clamp so changing group never leaves statIdx out-of-range
  const safeStatIdx = Math.min(statIdx, group.stats.length - 1)
  const stat        = group.stats[safeStatIdx]

  const teamOptions = useMemo(
    () => [...new Set(rawPlayers.map(p => p.team_name))].sort(),
    [rawPlayers],
  )

  // The minimum volume of the statistic (#763), computed over the whole competition, not over the filtered players
  const minimum = useMemo(() => minimumFor(rawPlayers, stat.volume), [rawPlayers, stat.volume])

  // Global ranking: min-minutes + min-games filters and the minimum volume, NO team/player filter → real league position
  const [allRanked, belowMinimum] = useMemo(() => {
    let list = rawPlayers
    if (minMin > 0)   list = list.filter(p => p.minutes_per_game >= minMin)
    if (minGames > 0) list = list.filter(p => (p.games_played ?? 0) >= minGames)
    const qualified = list.filter(p => minimum.qualifies(p))
    const ranked = [...qualified].sort((a, b) => {
      const av = (a[stat.key] as number) ?? 0
      const bv = (b[stat.key] as number) ?? 0
      return stat.reverse ? av - bv : bv - av
    })
    return [ranked, list.length - qualified.length] as const
  }, [rawPlayers, stat, minMin, minGames, minimum])

  // Map player_id → globally-ranked position (1-indexed)
  const globalRankMap = useMemo(
    () => new Map(allRanked.map((p, i) => [p.player_id, i + 1])),
    [allRanked],
  )

  // Visible subset after team + player search filters (rank stays global)
  const filteredRanked = useMemo(() => {
    let list = allRanked
    if (teamFilter)   list = list.filter(p => p.team_name === teamFilter)
    if (playerSearch) list = list.filter(p =>
      p.player_name.toLowerCase().includes(playerSearch.toLowerCase()),
    )
    return list
  }, [allRanked, teamFilter, playerSearch])

  const leaderVal = allRanked.length > 0 ? ((allRanked[0][stat.key] as number) ?? 0) : 0
  const maxVal    = Math.max(...allRanked.map(p => (p[stat.key] as number) ?? 0), 0.001)

  // Export (issue #759): the whole ranking under the filters (the page shows 30), with the position of the league and the gap to its leader; PNG and PDF capture the list
  const listRef = useRef<HTMLDivElement>(null)
  const round2  = (n: number) => Math.round(n * 100) / 100
  const csvData = useMemo(() => filteredRanked.map(p => {
    const val = (p[stat.key] as number) ?? 0
    return { rank: globalRankMap.get(p.player_id) ?? 0, player: p.player_name, team: p.team_name, games: p.games_played, value: round2(val), gap: -Math.abs(round2(val - leaderVal)) }
  }), [filteredRanked, globalRankMap, stat, leaderVal])
  const csvHeaders = [
    { key: 'rank', label: 'Puesto' }, { key: 'player', label: 'Jugadora' }, { key: 'team', label: 'Equipo' }, { key: 'games', label: 'PJ' },
    { key: 'value', label: stat.label }, { key: 'gap', label: 'Dif. con el líder' },
  ]

  if (!collection) {
    return <NoCollection />
  }

  return (
    <PageTransition>
      <div className="space-y-4">

        {/* Header */}
        <PageHeader title="Rankings de Jugadores" subtitle={collection.label}
          actions={!isLoading && filteredRanked.length > 0 ? (
            <ExportButton filename={`ranking_${stat.key}_${collection.name}`} pdfTitle={`Ranking — ${stat.label} — ${collection.label}`}
              csvData={csvData} csvHeaders={csvHeaders} captureRef={listRef} />
          ) : undefined} />

        {/* Group tabs (Básicas / Tiro / Avanzadas) */}
        <Tabs label="Grupos de estadísticas" tabs={STAT_GROUPS.map((g, i) => ({ id: String(i), label: g.label }))} value={String(groupIdx)}
          onChange={id => { setGroupIdx(Number(id)); setStatIdx(0) }} />

        {/* Stat tabs within the active group (scrollable on mobile) */}
        <div className="overflow-x-auto pb-1">
          <div className="flex gap-2 min-w-max">
            {group.stats.map((s, i) => (
              <Button
                key={s.key as string}
                variant="ghost"
                size="sm"
                aria-pressed={i === safeStatIdx}
                onClick={() => setStatIdx(i)}
                className={[
                  'rounded-full border font-medium whitespace-nowrap',
                  i === safeStatIdx
                    ? 'bg-accent/30 text-accent-text border-accent/40'
                    : 'bg-surface text-ink-muted border-line hover:text-ink',
                ].join(' ')}
              >
                {s.label}
              </Button>
            ))}
          </div>
        </div>

        {/* Filters row */}
        <div className="flex flex-wrap items-center gap-3">
          {/* Min minutes */}
          <label className="flex items-center gap-2 text-xs text-ink-faint" title="Solo entran en el ranking los jugadores con al menos estos minutos por partido">
            MIN &ge;
            <Input
              type="number"
              min={0}
              max={40}
              step={1}
              value={minMin}
              onChange={e => setMinMin(Number(e.target.value))}
              className="w-16 py-1 text-xs text-center"
            />
            min/partido
          </label>

          {/* Min games */}
          <label className="flex items-center gap-2 text-xs text-ink-faint">
            PJ &ge;
            <Input
              type="number"
              min={1}
              max={40}
              step={1}
              value={minGames}
              onChange={e => setMinGames(Math.max(1, Number(e.target.value)))}
              className="w-14 py-1 text-xs text-center"
            />
            partidos
          </label>

          {/* Team filter */}
          <Field label="Filtrar por equipo" className="min-w-[12rem]">
            <Select value={teamFilter} onChange={e => setTeamFilter(e.target.value)} className="py-1.5 text-xs"
              options={[{ value: '', label: 'Todos los equipos' }, ...teamOptions.map(t => ({ value: t, label: t }))]} />
          </Field>

          {/* Player search */}
          <Field label="Buscar jugador" className="w-48">
            <Input type="text" placeholder="Buscar jugador…" value={playerSearch} onChange={e => setPlayerSearch(e.target.value)} className="py-1.5 text-xs" />
          </Field>

          {rawPlayers.length > 0 && <span className="text-xs text-ink-faint ml-auto">{filteredRanked.length} jugadores</span>}
        </div>

        {/* The minimum of the category: what it counts and who is left out (#763) */}
        {rawPlayers.length > 0 && (
          <p className="text-xs text-ink-muted">
            Mínimo: {fmt(minimum.perTeamGame)} {VOLUME[stat.volume].unit} por partido del equipo ({rankingRule(POPULATIONS.ranking)})
            {belowMinimum > 0 && <> · {belowMinimum} {belowMinimum === 1 ? 'jugadora fuera' : 'jugadoras fuera'} de este ranking</>}
          </p>
        )}

        {/* Ranked list */}
        {isLoading ? (
          <div className="space-y-2">
            {Array.from({ length: 10 }).map((_, i) => (
              <div key={i} className="h-12 rounded-card animate-pulse bg-surface/60" />
            ))}
          </div>
        ) : filteredRanked.length === 0 ? (
          <NoData><p className="py-16 text-center text-sm text-ink-faint">Sin resultados para los filtros aplicados.</p></NoData>
        ) : (
          <div ref={listRef} className="space-y-1.5">
            {filteredRanked.slice(0, 30).map((player, idx) => {
              // Composite key: player_id may be empty/null for some entries — fall back to
              // name+team to avoid React key collisions that cause DOM nodes to persist.
              const rowKey    = player.player_id
                ? player.player_id
                : `${player.player_name}__${player.team_name}__${idx}`
              const rank      = globalRankMap.get(player.player_id) ?? 0
              const val       = (player[stat.key] as number) ?? 0
              const barPct    = maxVal > 0 ? (val / maxVal) * 100 : 0
              const medal     = MEDAL[rank]
              const MedalIcon = medal?.icon
              const rawDelta  = stat.reverse ? val - leaderVal : leaderVal - val
              const deltaStr  = rank === 1 ? '—' : `-${fmt(Math.abs(rawDelta))}`

              return (
                <div
                  key={rowKey}
                  className={[
                    'relative flex items-center gap-3 px-4 py-3 rounded-card border overflow-hidden',
                    medal
                      ? `${medal.bg} border-line/60`
                      : 'bg-surface border-line',
                  ].join(' ')}
                >
                  {/* Bar fill */}
                  <div
                    className="absolute inset-y-0 left-0 bg-accent/8 pointer-events-none"
                    style={{ width: `${Math.min(barPct, 100)}%` }}
                  />

                  {/* Rank / medal icon */}
                  <span className={`w-8 shrink-0 flex items-center justify-center font-bold text-sm ${medal ? medal.text : 'text-ink-faint'}`}>
                    {MedalIcon ? <MedalIcon className="w-5 h-5" /> : rank}
                  </span>

                  {/* Player info */}
                  <div className="flex-1 min-w-0">
                    <p className="text-sm"><PlayerCell name={player.player_name} /></p>
                    <p className="flex gap-2 text-xs text-ink-faint">
                      <span title={player.team_name} className="truncate">{player.team_name}</span>
                      <span className="shrink-0">{player.games_played}PJ</span>
                    </p>
                  </div>

                  {/* Value + delta vs league leader */}
                  <div className="shrink-0 text-right">
                    <span className={`block text-lg font-bold tabular-nums leading-tight ${medal ? medal.text : 'text-ink'}`}>
                      {stat.format(val)}
                    </span>
                    <span className={`block text-xs tabular-nums font-medium ${rank === 1 ? 'text-ink-faint' : 'text-ink-muted'}`}>
                      {deltaStr}
                    </span>
                  </div>
                </div>
              )
            })}
          </div>
        )}

        {filteredRanked.length > 30 && (
          <p className="text-xs text-center text-ink-faint">Mostrando los 30 primeros de {filteredRanked.length}</p>
        )}

      </div>
    </PageTransition>
  )
}

