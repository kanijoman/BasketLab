/**
 * ShotChartPage — Fase 3
 * Cancha FIBA SVG interactiva con heatmap de zonas por eficiencia.
 * Colecciones FEB (SHOTCHART) y FBCYL (coordenadas por jugador). Colores relativos a la liga.
 */
import { useState, useMemo, useEffect, useRef } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useLeftPlayers } from '@/lib/useLeftPlayers'
import { X } from 'lucide-react'

import { useCollection } from '@/context/CollectionContext'
import { courtOf } from '@/lib/courts'
import { getLiveTeamNames, getShotZones, getShotRaw, getPlayerStats, getPlayerQuartiles, type ShotZoneData, type PlayerStat, type ShotRawData, type TeamEntry } from '@/api/client'
import PageTransition from '@/components/ui/PageTransition'
import PageHeader from '@/components/ui/PageHeader'
import SegmentedControl from '@/components/ui/SegmentedControl'
import { IconButton } from '@/components/ui/Button'
import { Select } from '@/components/ui/Field'
import FibaCourtSVG from '@/components/ui/FibaCourtSVG'
import ExportButton from '@/components/ui/ExportButton'
import Tooltip from '@/components/ui/Tooltip'
import { STAT_LABELS } from '@/lib/statLabels'
import { useChartTheme } from '@/lib/chartTheme'
import { ratingColor, ratingFromQuartiles, ratingTextClass } from '@/lib/zoneRating'

// -- Helpers ------------------------------------------------------------------

// -- Component ----------------------------------------------------------------

export default function ShotChartPage() {
  const chart = useChartTheme()
  const { collection } = useCollection()

  const [viewMode, setViewMode] = useState<'team' | 'player'>('team')
  const [selectedTeam, setSelectedTeam] = useState<string>('')
  const [selectedPlayer, setSelectedPlayer] = useState<string>('')
  const [highlightZone, setHighlightZone] = useState<string | null>(null)
  const [vizMode, setVizMode] = useState<'zones' | 'scatter' | 'heatmap'>('zones')
  const [shotFilter, setShotFilter] = useState<'all' | 'made' | 'missed'>('all')

  // Fetch team list for selector
  const { data: teamList = [] } = useQuery<TeamEntry[]>({
    queryKey: ['team-list', collection?.name],
    queryFn: () => getLiveTeamNames(collection!.name),
    enabled: Boolean(collection),
    staleTime: 10 * 60_000,
  })

  // Derive display name from selected team ID
  const selectedTeamName = teamList.find(t => t.id === selectedTeam)?.name ?? ''

  // Load players whenever a team is selected (pre-caches for player mode)
  const { data: everybody = [] } = useQuery<PlayerStat[]>({
    queryKey: ['shot-player-list', collection?.name],
    queryFn: () => getPlayerStats(collection!.name),
    enabled: Boolean(collection) && Boolean(selectedTeam),
    staleTime: 10 * 60_000,
  })

  // Whoever has left the selected team (a baja in his line of the FEB, #1082) is not offered; the others of the league stay
  const left = useLeftPlayers(collection?.name, selectedTeam)
  const playerList = useMemo(() => (left.size ? everybody.filter(p => !left.has(String(p.player_id))) : everybody), [everybody, left])

  // League quartiles: players' 2P% / 3P% are coloured against the league, not fixed thresholds
  const { data: playerQuartiles } = useQuery({
    queryKey: ['player-quartiles', collection?.name],
    queryFn: () => getPlayerQuartiles(collection!.name),
    enabled: Boolean(collection),
    staleTime: 30 * 60_000,
  })

  // Changing mode never changes selectedTeam; only reset the player selection
  useEffect(() => {
    setSelectedPlayer('')
  }, [viewMode])

  const hasFilter = viewMode === 'team' ? Boolean(selectedTeam) : Boolean(selectedPlayer)

  // Fetch shot zones for selected team or player
  const { data: zones = [], isLoading } = useQuery<ShotZoneData[]>({
    queryKey: ['shot-zones', collection?.name, viewMode, selectedTeam, selectedPlayer],
    queryFn: () =>
      viewMode === 'team'
        ? getShotZones(collection!.name, { team_id: selectedTeam || undefined, compare: 'league' })
        : getShotZones(collection!.name, { player: selectedPlayer || undefined, compare: 'league' }),
    enabled: Boolean(collection) && hasFilter,
    staleTime: 5 * 60_000,
  })

  // Fetch individual shot coordinates for scatter / heatmap modes
  const { data: rawShots = [], isLoading: rawLoading } = useQuery<ShotRawData[]>({
    queryKey: ['shot-raw', collection?.name, viewMode, selectedTeam, selectedPlayer],
    queryFn: () =>
      viewMode === 'team'
        ? getShotRaw(collection!.name, { team_id: selectedTeam || undefined })
        : getShotRaw(collection!.name, { player: selectedPlayer || undefined }),
    enabled: Boolean(collection) && hasFilter && vizMode !== 'zones',
    staleTime: 5 * 60_000,
  })

  const totalFga = useMemo(() => zones.reduce((s, z) => s + z.fga, 0), [zones])
  const totalFgm = useMemo(() => zones.reduce((s, z) => s + z.fgm, 0), [zones])
  const hasAnyData = useMemo(() => zones.some(z => z.fga > 0), [zones])

  // Client-side made/missed filter for scatter and heatmap
  const filteredShots = useMemo(() =>
    shotFilter === 'all' ? rawShots :
    rawShots.filter(s => shotFilter === 'made' ? s.made : !s.made),
  [rawShots, shotFilter])

  const anyLoading = isLoading || (vizMode !== 'zones' && rawLoading)

  // Players of the selected team, sorted by PPG desc for easy scanning
  const teamPlayers = useMemo(() =>
    playerList
      .filter(p => p.team_name === selectedTeamName)
      .sort((a, b) => b.points_per_game - a.points_per_game),
  [playerList, selectedTeamName])

  const courtRef = useRef<SVGSVGElement>(null)

  const zonesCsvHeaders: { key: string; label: string }[] = [
    { key: 'zone_label', label: 'Zona' },
    { key: 'fgm',        label: 'T.I.' },
    { key: 'fga',        label: 'T.A.' },
    { key: 'fg_pct',     label: '%TF' },
    { key: 'points',     label: 'Tipo' },
  ]

  const exportLabel = useMemo(() => {
    if (viewMode === 'player' && selectedPlayer) {
      return playerList.find(p => p.player_id === selectedPlayer)?.player_name ?? selectedPlayer
    }
    return selectedTeamName
  }, [viewMode, selectedPlayer, selectedTeamName, playerList])

  return (
    <PageTransition>
      <div className="space-y-4">
        {/* Header */}
        <PageHeader title="Gráficos de Tiro" subtitle={collection?.label}
          actions={
            <ExportButton
              filename={`tiros_${exportLabel}_${collection?.name ?? ''}`}
              captureRef={courtRef as unknown as import('react').RefObject<HTMLElement>}
              pdfTitle={`Gráfico de Tiro — ${exportLabel || 'selección'} — ${collection?.label ?? ''}`}
              csvData={zones.map(z => ({ ...z, points: z.points === 3 ? '3P' : '2P' }))}
              csvHeaders={zonesCsvHeaders}
            />
          }
        />

        {/* Controls */}
        <div className="card p-4 flex flex-wrap gap-3 items-center">
          <SegmentedControl label="Ver por" size="md" value={viewMode} onChange={setViewMode}
            options={[{ value: 'team', label: 'Equipo' }, { value: 'player', label: 'Jugador' }]} />

          {/* Team selector — shared between both modes */}
          <div className="w-56">
            <Select aria-label="Equipo" value={selectedTeam}
              onChange={e => { setSelectedTeam(e.target.value); setSelectedPlayer('') }}>
              <option value="">— Selecciona equipo —</option>
              {teamList.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
            </Select>
          </div>

          {/* Active player chip — shown in player mode once a player is picked from the table */}
          {viewMode === 'player' && selectedPlayer && (() => {
            const p = playerList.find(pl => pl.player_id === selectedPlayer)
            return p ? (
              <span className="flex items-center gap-1.5 bg-secondary/20 text-secondary-text text-xs font-medium pl-2.5 pr-1 py-0.5 rounded-full">
                {p.player_name}
                <IconButton icon={X} size="sm" label="Quitar selección de jugador" onClick={() => setSelectedPlayer('')} />
              </span>
            ) : null
          })()}

          {/* Visualization mode toggle */}
          <SegmentedControl label="Visualización" size="md" value={vizMode} onChange={setVizMode} className="ml-auto"
            options={[{ value: 'zones', label: 'Zonas' }, { value: 'scatter', label: 'Scatter' }, { value: 'heatmap', label: 'Calor' }]} />

          {/* Shot result filter — scatter and heatmap only */}
          {vizMode !== 'zones' && (
            <SegmentedControl label="Resultado del tiro" size="md" value={shotFilter} onChange={setShotFilter}
              options={[{ value: 'all', label: 'Todos' }, { value: 'made', label: 'Aciertos' }, { value: 'missed', label: 'Fallos' }]} />
          )}
        </div>

        {/* Main layout: court + stats */}
        <div className="grid grid-cols-1 lg:grid-cols-[auto_1fr] gap-4">
          {/* Court */}
          <div className="card p-4 flex flex-col items-center gap-2">
            {anyLoading ? (
              <div className="w-[450px] h-[420px] flex items-center justify-center">
                <div className="w-8 h-8 border-2 border-secondary-text border-t-transparent rounded-full animate-spin" />
              </div>
            ) : (
              <FibaCourtSVG
                svgRef={courtRef}
                court={courtOf(collection?.name)}
                zones={hasFilter && vizMode === 'zones' ? zones : []}
                vizMode={vizMode}
                rawShots={vizMode !== 'zones' ? filteredShots : undefined}
                onZoneClick={vizMode === 'zones' ? setHighlightZone : undefined}
                highlightZone={vizMode === 'zones' ? highlightZone : null}
              />
            )}
            {/* Legend */}
            {vizMode === 'zones' ? (
              // the colours are the rating against the league and the court draws their legend (issue #811): the page only says what the court does not, the size
              <div className="flex items-center gap-4 mt-1 text-xs text-ink-muted">
                <span className="italic">Tamaño = volumen de tiros · color = rendimiento frente al promedio de la liga</span>
              </div>
            ) : vizMode === 'scatter' ? (
              <div className="flex items-center gap-4 mt-1 text-xs text-ink-muted">
                <span className="flex items-center gap-1">
                  <span className="w-3 h-3 rounded-full inline-block bg-ok opacity-80" />
                  Acierto
                </span>
                <span className="flex items-center gap-1">
                  <span className="w-3 h-3 rounded-full inline-block bg-bad opacity-80" />
                  Fallo
                </span>
                <span className="ml-2 italic">{filteredShots.length} tiros</span>
              </div>
            ) : (
              <div className="flex items-center gap-4 mt-1 text-xs text-ink-muted">
                <span className="flex items-center gap-1">
                  <span className="w-3 h-3 rounded-full inline-block bg-chart-1 opacity-80" />
                  Densidad de tiros
                </span>
                <span className="ml-2 italic">{filteredShots.length} tiros</span>
              </div>
            )}
          </div>

          <div className="flex flex-col gap-4">

            {/* Player picker — visible in player mode once a team is selected */}
            {viewMode === 'player' && selectedTeam && (
              <div className="card p-0 overflow-hidden">
                <div className="p-3 border-b border-line">
                  <p className="text-sm font-medium text-ink">Jugadores — {selectedTeam}</p>
                  <p className="text-xs text-ink-muted mt-0.5">Clic en una fila para ver el mapa de tiro individual</p>
                </div>
                {teamPlayers.length === 0 ? (
                  <div className="p-6 flex justify-center">
                    <div className="w-5 h-5 border-2 border-secondary-text border-t-transparent rounded-full animate-spin" />
                  </div>
                ) : (
                  <div className="overflow-y-auto max-h-56">
                    <table className="w-full text-sm">
                      <thead className="sticky top-0 bg-canvas z-10">
                        <tr className="text-xs text-ink-muted uppercase tracking-wide border-b border-line/50">
                          <th className="px-3 py-2 text-left font-medium">Jugador</th>
                          <th className="px-3 py-2 text-right font-medium">Min</th>
                          <th className="px-3 py-2 text-right font-medium">Pts</th>
                          <th className="px-3 py-2 text-right font-medium">%2P</th>
                          <th className="px-3 py-2 text-right font-medium">%3P</th>
                        </tr>
                      </thead>
                      <tbody>
                        {teamPlayers.map(p => (
                          <tr
                            key={p.player_id}
                            onClick={() => setSelectedPlayer(prev => prev === p.player_id ? '' : p.player_id)}
                            className={`border-t border-line/50 cursor-pointer transition-colors ${
                              selectedPlayer === p.player_id
                                ? 'bg-secondary/15'
                                : 'hover:bg-surface-raised/50'
                            }`}
                          >
                            <td className={`px-3 py-2 font-medium ${
                              selectedPlayer === p.player_id ? 'text-secondary-text' : 'text-ink'
                            }`}>{p.player_name}</td>
                            <td className="px-3 py-2 text-right tabular-nums text-ink-muted">
                              {p.minutes_per_game.toFixed(0)}
                            </td>
                            <td className="px-3 py-2 text-right tabular-nums text-ink-muted">
                              {p.points_per_game.toFixed(1)}
                            </td>
                            <td className={`px-3 py-2 text-right tabular-nums font-medium ${
                              p.fg2_percentage != null ? ratingTextClass(ratingFromQuartiles(p.fg2_percentage, playerQuartiles?.fg2_percentage)) : 'text-ink-muted'
                            }`}>
                              {p.fg2_percentage != null ? `${p.fg2_percentage.toFixed(0)}%` : '—'}
                            </td>
                            <td className={`px-3 py-2 text-right tabular-nums font-medium ${
                              p.fg3_percentage != null ? ratingTextClass(ratingFromQuartiles(p.fg3_percentage, playerQuartiles?.fg3_percentage)) : 'text-ink-muted'
                            }`}>
                              {p.fg3_percentage != null ? `${p.fg3_percentage.toFixed(0)}%` : '—'}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}

            {/* Zone stats */}
            <div className="card p-0 overflow-hidden">
              <div className="p-3 border-b border-line">
                <p className="text-sm font-medium text-ink">Estadísticas por Zona</p>
                {totalFga > 0 && (
                  <p className="text-xs text-ink-muted mt-0.5">
                    Total: {totalFgm}/{totalFga} ({(totalFgm / totalFga * 100).toFixed(1)}%)
                  </p>
                )}
              </div>
              {!hasFilter ? (
                <div className="p-8 text-center text-ink-muted text-sm">
                  {viewMode === 'player' && selectedTeam
                    ? 'Selecciona un jugador de la tabla para ver su mapa de tiro'
                    : viewMode === 'player'
                    ? 'Selecciona un equipo para acceder a los jugadores'
                    : 'Selecciona un equipo para ver estadísticas por zona'}
                </div>
              ) : anyLoading ? (
                <div className="p-8 flex justify-center">
                  <div className="w-6 h-6 border-2 border-secondary-text border-t-transparent rounded-full animate-spin" />
                </div>
              ) : !hasAnyData ? (
                <div className="p-8 text-center text-ink-muted text-sm">
                  No se encontraron datos de lanzamiento para esta selección.
                </div>
              ) : (
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-xs text-ink-muted uppercase tracking-wide">
                      <th className="px-3 py-2 text-left font-medium">Zona</th>
                      <th className="px-3 py-2 text-right font-medium">
                        <Tooltip text={`${STAT_LABELS['T.I.'].label}: ${STAT_LABELS['T.I.'].description}`}>T.I.</Tooltip>
                      </th>
                      <th className="px-3 py-2 text-right font-medium">
                        <Tooltip text={`${STAT_LABELS['T.A.'].label}: ${STAT_LABELS['T.A.'].description}`}>T.A.</Tooltip>
                      </th>
                      <th className="px-3 py-2 text-right font-medium">
                        <Tooltip text={`${STAT_LABELS['%TF'].label}: ${STAT_LABELS['%TF'].description}`}>%TF</Tooltip>
                      </th>
                      <th className="px-3 py-2 text-right font-medium">
                        <Tooltip text="Diferencia en puntos porcentuales frente a la media de la liga en esta zona">vs liga</Tooltip>
                      </th>
                      <th className="px-3 py-2 text-right font-medium">
                        <Tooltip text={`${STAT_LABELS['Pts'].label}: ${STAT_LABELS['Pts'].description}`}>Pts</Tooltip>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {zones.map(z => (
                      <tr
                        key={z.zone}
                        onClick={() => setHighlightZone(prev => prev === z.zone ? null : z.zone)}
                        className={`border-t border-line/50 cursor-pointer transition-colors ${
                          highlightZone === z.zone ? 'bg-surface-raised' : 'hover:bg-surface-raised/50'
                        }`}
                      >
                        <td className="px-3 py-2 text-ink">
                          <span className="flex items-center gap-1.5">
                            <span
                              className="w-2 h-2 rounded-full inline-block flex-shrink-0"
                              style={{ backgroundColor: z.fga > 0 ? ratingColor(z.rating, chart) : ratingColor('none', chart) }}
                            />
                            {z.zone_label}
                          </span>
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums text-ink-muted">{z.fgm}</td>
                        <td className="px-3 py-2 text-right tabular-nums text-ink-muted">{z.fga}</td>
                        <td className={`px-3 py-2 text-right tabular-nums font-medium ${z.fga > 0 ? ratingTextClass(z.rating) : 'text-ink-muted'}`}>
                          {z.fga > 0 ? `${z.fg_pct.toFixed(1)}%` : '—'}
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums text-ink-muted"
                            title={z.low_sample ? 'Muestra pequeña: valoración poco fiable' : undefined}>
                          {z.delta_pp != null && z.fga > 0
                            ? `${z.delta_pp > 0 ? '+' : ''}${z.delta_pp.toFixed(1)} pp${z.low_sample ? ' *' : ''}`
                            : '—'}
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums text-ink-muted">
                          {z.points === 3 ? '3P' : '2P'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>

          </div>
        </div>
      </div>
    </PageTransition>
  )
}
