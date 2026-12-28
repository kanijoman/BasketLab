/**
 * InOutPage — Fase 4
 * Impacto de jugadores dentro/fuera de la cancha con cards ON/OFF.
 */
import { useMemo, useRef, useState } from 'react'
import { useTeamOptions } from '@/lib/useTeamOptions'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeftRight, Users } from 'lucide-react'

import { useCollection } from '@/context/CollectionContext'
import {
  getPlayerStats,
  getInOutAnalysis,
  type InOutResult,
  type InOutStatBlock,
  type PlayerStat,
} from '@/api/client'
import PageTransition from '@/components/ui/PageTransition'
import PageHeader from '@/components/ui/PageHeader'
import Tabs from '@/components/ui/Tabs'
import ExportButton from '@/components/ui/ExportButton'
import PlayerSelect from '@/components/PlayerSelect'
import { playerKey } from '@/lib/playerKey'
import { inoutRows, inoutVsRows } from '@/lib/inoutExport'

// -- Helpers ------------------------------------------------------------------

function delta(a: number | undefined, b: number | undefined): number {
  return (a ?? 0) - (b ?? 0)
}

function DeltaBar({ value, label }: { value: number; label: string }) {
  const pct = Math.min(Math.abs(value) * 5, 100)
  const color = value >= 0 ? 'bg-ok' : 'bg-bad'
  const sign  = value >= 0 ? '+' : ''
  return (
    <div className="flex flex-col gap-0.5">
      <span className="text-xs text-ink-muted">{label}</span>
      <div className="flex items-center gap-2">
        <div className="flex-1 h-2 bg-surface-raised rounded-full overflow-hidden">
          <div className={`h-full rounded-full ${color}`} style={{ width: `${pct}%` }} />
        </div>
        <span className={`text-xs font-mono font-semibold w-12 text-right ${value >= 0 ? 'text-ok' : 'text-bad'}`}>
          {sign}{value.toFixed(1)}
        </span>
      </div>
    </div>
  )
}

function fmt(v: number | undefined, dec = 1): string {
  return v != null ? v.toFixed(dec) : '—'
}

function StatRow({ label, val }: { label: string; val: string }) {
  return (
    <div className="flex justify-between text-sm">
      <span className="text-ink-muted">{label}</span>
      <span className="font-mono text-ink">{val}</span>
    </div>
  )
}

function StatCard({ label, block, accent }: { label: string; block: InOutStatBlock; accent: string }) {
  const nr = block.net_rating ?? 0
  return (
    <div className={`card p-4 flex-1 border-t-2 ${accent} space-y-3`}>
      <h3 className="text-sm font-semibold text-ink">{label}</h3>

      {/* Ratings */}
      <div>
        <p className="text-xs font-semibold text-ink-muted uppercase tracking-wide mb-1">Rating</p>
        <div className="space-y-0.5">
          <div className="flex justify-between text-sm">
            <span className="text-ink-muted">Net Rating</span>
            <span className={`font-mono font-semibold ${nr >= 0 ? 'text-ok' : 'text-bad'}`}>
              {nr >= 0 ? '+' : ''}{fmt(block.net_rating)}
            </span>
          </div>
          <StatRow label="ORtg" val={fmt(block.offensive_rating)} />
          <StatRow label="DRtg" val={fmt(block.defensive_rating)} />
          <StatRow label="Poss/40min" val={fmt(block.possessions_per_40)} />
        </div>
      </div>

      {/* Shooting */}
      <div>
        <p className="text-xs font-semibold text-ink-muted uppercase tracking-wide mb-1">Tiro</p>
        <div className="space-y-0.5">
          <StatRow label="Pts a favor"  val={fmt(block.points_for)} />
          <StatRow label="Pts en contra" val={fmt(block.points_against)} />
          <StatRow label="eFG%"  val={`${fmt(block.efg_percentage)}%`} />
          <StatRow label="TS%"   val={`${fmt(block.true_shooting)}%`} />
          <StatRow label="T2"    val={`${block.fg2_made ?? '—'}/${block.fg2_attempts ?? '—'} (${fmt(block.fg2_percentage)}%)`} />
          <StatRow label="T3"    val={`${block.fg3_made ?? '—'}/${block.fg3_attempts ?? '—'} (${fmt(block.fg3_percentage)}%)`} />
          <StatRow label="TL"    val={`${block.ft_made ?? '—'}/${block.ft_attempts ?? '—'} (${fmt(block.ft_percentage)}%)`} />
          <StatRow label="3Pr"   val={`${fmt(block.three_point_rate)}%`} />
          <StatRow label="FTr"   val={`${fmt(block.free_throw_rate)}%`} />
        </div>
      </div>

      {/* Rebounding */}
      <div>
        <p className="text-xs font-semibold text-ink-muted uppercase tracking-wide mb-1">Rebotes</p>
        <div className="space-y-0.5">
          <StatRow label="OR%"  val={`${fmt(block.offensive_rebound_rate)}%`} />
          <StatRow label="DR%"  val={`${fmt(block.defensive_rebound_rate)}%`} />
          <StatRow label="REB-O" val={String(block.off_rebounds ?? '—')} />
          <StatRow label="REB-D" val={String(block.def_rebounds ?? '—')} />
        </div>
      </div>

      {/* Other */}
      <div>
        <p className="text-xs font-semibold text-ink-muted uppercase tracking-wide mb-1">Otros</p>
        <div className="space-y-0.5">
          <StatRow label="%AST"  val={`${fmt(block.assist_rate)}%`} />
          <StatRow label="%TO"   val={`${fmt(block.turnover_rate)}%`} />
          <StatRow label="AST"   val={String(block.assists ?? '—')} />
          <StatRow label="TOV"   val={String(block.turnovers ?? '—')} />
          <StatRow label="STL"   val={String(block.steals ?? '—')} />
          <StatRow label="BLK"   val={String(block.blocks ?? '—')} />
          <StatRow label="Minutos" val={fmt(block.minutes, 0)} />
        </div>
      </div>
    </div>
  )
}

// -- Component ----------------------------------------------------------------

const TABS = ['IN/OUT', 'IN vs IN'] as const

export default function InOutPage() {
  const { collection } = useCollection()
  const [tab, setTab]       = useState<typeof TABS[number]>('IN/OUT')
  const [p1, setP1]         = useState('')
  const [together1, setT1]  = useState('')
  const [together2, setT2]  = useState('')

  const { data: players = [] } = useQuery<PlayerStat[]>({
    queryKey: ['player-list', collection?.name],
    queryFn:  () => getPlayerStats(collection!.name),
    enabled:  Boolean(collection),
    staleTime: 5 * 60_000,
    select: rows => [...rows].sort((a, b) => a.player_name.localeCompare(b.player_name)),
  })

  // Independent team list — available before player data loads; use team_id for stable matching
  const teamList = useTeamOptions(collection?.name, { onlyWithId: true })

  const { data: inoutRaw, isFetching: inoutLoading } = useQuery({
    queryKey: ['inout', collection?.name, p1],
    queryFn:  () => getInOutAnalysis(collection!.name, p1),
    enabled:  Boolean(collection) && Boolean(p1),
  })

  // IN vs IN: independent ON-court queries for each player
  const { data: inout1Raw, isFetching: inout1Loading } = useQuery({
    queryKey: ['inout', collection?.name, together1],
    queryFn:  () => getInOutAnalysis(collection!.name, together1),
    enabled:  Boolean(collection) && Boolean(together1),
  })
  const { data: inout2Raw, isFetching: inout2Loading } = useQuery({
    queryKey: ['inout', collection?.name, together2],
    queryFn:  () => getInOutAnalysis(collection!.name, together2),
    enabled:  Boolean(collection) && Boolean(together2),
  })

  // The analysis that is published (and the API's) carries no name of the player nor of his team: they come from the list of the competition. One that cannot be made comes empty: nothing to show.
  const named = (raw: InOutResult | null | undefined, id: string): InOutResult | null => {
    if (!raw?.on || !raw?.off) return null
    const known = players.find(p => playerKey(p) === id || String(p.player_id) === id)
    return { ...raw, player_name: raw.player_name || known?.player_name || '', team_name: raw.team_name || known?.team_name || '' }
  }
  const inout = useMemo(() => named(inoutRaw, p1), [inoutRaw, p1, players])           // eslint-disable-line react-hooks/exhaustive-deps
  const inout1 = useMemo(() => named(inout1Raw, together1), [inout1Raw, together1, players])  // eslint-disable-line react-hooks/exhaustive-deps
  const inout2 = useMemo(() => named(inout2Raw, together2), [inout2Raw, together2, players])  // eslint-disable-line react-hooks/exhaustive-deps

  // Export (issue #759): the figures of the cards and a capture of the results; only when there is something to export
  const resultsRef = useRef<HTMLDivElement>(null)
  const slug = (text: string) => (text || 'jugador').replace(/[^\p{L}\p{N}]+/gu, '_').replace(/^_|_$/g, '')
  const vsReady = Boolean(inout1 && inout2 && !inout1Loading && !inout2Loading)
  const exportOptions = useMemo(() => {
    const where = collection?.name ?? ''
    if (tab === 'IN/OUT' && inout && !inoutLoading) {
      return {
        filename: `inout_${slug(inout.player_name)}_${where}`,
        pdfTitle: `Análisis IN/OUT — ${inout.player_name} — ${collection?.label ?? ''}`,
        csvHeaders: [{ key: 'stat', label: 'Estadística' }, { key: 'on', label: 'ON' }, { key: 'off', label: 'OFF' }, { key: 'diff', label: 'ON − OFF' }],
        csvData: inoutRows(inout.on, inout.off) as unknown as Record<string, unknown>[],
      }
    }
    if (tab === 'IN vs IN' && vsReady && inout1 && inout2) {
      return {
        filename: `inout_${slug(inout1.player_name)}_vs_${slug(inout2.player_name)}_${where}`,
        pdfTitle: `IN vs IN — ${inout1.player_name} / ${inout2.player_name} — ${collection?.label ?? ''}`,
        csvHeaders: [{ key: 'stat', label: 'Estadística' }, { key: 'a', label: `${inout1.player_name} (ON)` }, { key: 'b', label: `${inout2.player_name} (ON)` }, { key: 'diff', label: 'Diferencia' }],
        csvData: inoutVsRows(inout1.on, inout2.on) as unknown as Record<string, unknown>[],
      }
    }
    return null
  }, [tab, inout, inoutLoading, inout1, inout2, vsReady, collection?.name, collection?.label])

  return (
    <PageTransition>
      <div className="space-y-4">
        <PageHeader title="Análisis IN/OUT" subtitle={collection?.label}
          actions={exportOptions ? <ExportButton {...exportOptions} captureRef={resultsRef} /> : undefined} />

        <Tabs label="Vistas del análisis IN/OUT" tabs={TABS.map(t => ({ id: t, label: t }))} value={tab} onChange={setTab} />

        {/* IN/OUT Tab */}
        {tab === 'IN/OUT' && (
          <div className="space-y-4">
            <div className="card p-4 max-w-xl">
              <PlayerSelect collection={collection?.name} key={collection?.name ?? ''} label="Jugador" value={p1} onChange={setP1} players={players} teams={teamList} />
            </div>

            {inoutLoading && (
              <div className="text-sm text-ink-muted animate-pulse">Calculando impacto…</div>
            )}

            {inout && !inoutLoading && (
              <div ref={resultsRef} className="space-y-4">
                <div className="flex items-center gap-2">
                  <ArrowLeftRight className="w-4 h-4 shrink-0 text-secondary-text" />
                  <span className="text-sm font-medium text-ink">{inout.player_name}</span>
                  <span className="text-xs text-ink-muted">— {inout.team_name}</span>
                </div>

                {/* ON/OFF cards */}
                <div className="flex gap-3">
                  <StatCard label="🟢 En cancha (ON)" block={inout.on} accent="border-ok" />
                  <StatCard label="🔴 Fuera (OFF)"    block={inout.off} accent="border-bad" />
                </div>

                {/* Deltas */}
                <div className="card p-4">
                  <h3 className="text-xs font-semibold text-ink-muted uppercase tracking-wide mb-3">
                    Impacto diferencial (ON − OFF)
                  </h3>
                  <div className="space-y-2">
                    <DeltaBar value={delta(inout.on.net_rating, inout.off.net_rating)} label="Net Rating" />
                    <DeltaBar value={delta(inout.on.offensive_rating, inout.off.offensive_rating)} label="ORtg" />
                    <DeltaBar value={delta(inout.off.defensive_rating, inout.on.defensive_rating)} label="DRtg (↓ mejor)" />
                    <DeltaBar value={delta(inout.on.efg_percentage, inout.off.efg_percentage)} label="eFG%" />
                    <DeltaBar value={delta(inout.on.true_shooting, inout.off.true_shooting)} label="TS%" />
                    <DeltaBar value={delta(inout.on.offensive_rebound_rate, inout.off.offensive_rebound_rate)} label="OR%" />
                    <DeltaBar value={delta(inout.on.defensive_rebound_rate, inout.off.defensive_rebound_rate)} label="DR%" />
                    <DeltaBar value={delta(inout.off.turnover_rate, inout.on.turnover_rate)} label="%TO (↓ mejor)" />
                  </div>
                </div>
              </div>
            )}

            {!p1 && (
              <div className="card p-10 flex flex-col items-center gap-2 text-center">
                <ArrowLeftRight className="w-8 h-8 text-accent-text opacity-40" />
                <p className="text-ink-muted text-sm">Selecciona un jugador para ver su impacto IN/OUT.</p>
              </div>
            )}
          </div>
        )}

        {/* IN vs IN Tab */}
        {tab === 'IN vs IN' && (
          <div className="space-y-4">
            <div className="card p-4 grid grid-cols-2 gap-4 max-w-3xl">
              <PlayerSelect collection={collection?.name} key={`${collection?.name ?? ''}_1`} label="Jugador 1" value={together1} onChange={(v) => setT1(v)} players={players} teams={teamList} />
              <PlayerSelect collection={collection?.name} key={`${collection?.name ?? ''}_2`} label="Jugador 2" value={together2} onChange={(v) => setT2(v)} players={players.filter(p => playerKey(p) !== together1)} teams={teamList} />
            </div>

            {(inout1Loading || inout2Loading) && (
              <div className="text-sm text-ink-muted animate-pulse">Calculando impacto…</div>
            )}

            {inout1 && inout2 && !inout1Loading && !inout2Loading && (
              <div ref={resultsRef} className="space-y-4">
                <div className="flex items-center gap-2">
                  <Users className="w-4 h-4 shrink-0 text-secondary-text" />
                  <span className="text-sm font-medium text-ink">{inout1.player_name}</span>
                  <span className="text-xs text-ink-muted">vs</span>
                  <span className="text-sm font-medium text-ink">{inout2.player_name}</span>
                  <span className="text-xs text-ink-muted">— Impacto en pista (ON)</span>
                </div>

                {/* ON cards side by side */}
                <div className="flex gap-3">
                  <StatCard label={`🟢 ${inout1.player_name} (ON)`} block={inout1.on} accent="border-secondary" />
                  <StatCard label={`🟢 ${inout2.player_name} (ON)`} block={inout2.on} accent="border-accent" />
                </div>

                {/* Differential P1 ON − P2 ON */}
                <div className="card p-4">
                  <h3 className="text-xs font-semibold text-ink-muted uppercase tracking-wide mb-3">
                    Impacto diferencial ({inout1.player_name} − {inout2.player_name})
                  </h3>
                  <div className="space-y-2">
                    <DeltaBar value={delta(inout1.on.net_rating,            inout2.on.net_rating)}            label="Net Rating" />
                    <DeltaBar value={delta(inout1.on.offensive_rating,      inout2.on.offensive_rating)}      label="ORtg" />
                    <DeltaBar value={delta(inout2.on.defensive_rating,      inout1.on.defensive_rating)}      label="DRtg (↓ mejor)" />
                    <DeltaBar value={delta(inout1.on.efg_percentage,        inout2.on.efg_percentage)}        label="eFG%" />
                    <DeltaBar value={delta(inout1.on.true_shooting,         inout2.on.true_shooting)}         label="TS%" />
                    <DeltaBar value={delta(inout1.on.offensive_rebound_rate,inout2.on.offensive_rebound_rate)} label="OR%" />
                    <DeltaBar value={delta(inout1.on.defensive_rebound_rate,inout2.on.defensive_rebound_rate)} label="DR%" />
                  </div>
                </div>
              </div>
            )}

            {/* Partial load: one player selected */}
            {inout1 && !inout2 && !inout1Loading && together2 === '' && (
              <>
                <div className="flex items-center gap-2">
                  <ArrowLeftRight className="w-4 h-4 shrink-0 text-secondary-text" />
                  <span className="text-sm font-medium text-ink">{inout1.player_name} (ON)</span>
                </div>
                <div className="flex gap-3">
                  <StatCard label={`🟢 ${inout1.player_name} (ON)`} block={inout1.on} accent="border-secondary" />
                </div>
              </>
            )}

            {(!together1 && !together2) && (
              <div className="card p-10 flex flex-col items-center gap-2 text-center">
                <Users className="w-8 h-8 text-accent-text opacity-40" />
                <p className="text-ink-muted text-sm">Selecciona dos jugadores para comparar su impacto en pista (ON).</p>
              </div>
            )}
          </div>
        )}
      </div>
    </PageTransition>
  )
}
