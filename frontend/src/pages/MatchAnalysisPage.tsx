/**
 * MatchAnalysisPage — análisis estadístico de un partido concreto.
 *
 * Features:
 * - Selector de partido (lista con marcador y fecha)
 * - Scoreboard (marcador, equipos)
 * - Tabla comparativa con verde/rojo según equipo superior por estadística
 * - Agrupación por secciones (General, Tiro, Cuatro Factores, Avanzadas)
 */
import { useState, useRef } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Swords } from 'lucide-react'

import { useCollection } from '@/context/CollectionContext'
import { getMatchList, getMatchAnalysis, type MatchSummary } from '@/api/client'
import PageTransition from '@/components/ui/PageTransition'
import PageHeader from '@/components/ui/PageHeader'
import { Field, Select } from '@/components/ui/Field'
import ExportButton from '@/components/ui/ExportButton'
import ComparisonTable from './match/ComparisonTable'
import Scoreboard from './match/Scoreboard'

// ---------------------------------------------------------------------------
// Match selector
// ---------------------------------------------------------------------------

function formatDate(raw: string): string {
  if (!raw) return '—'
  // "DD-MM-YYYY - HH:MM" or ISO or "May 4, 2026 ..."
  const m = raw.match(/(\d{2})-(\d{2})-(\d{4})/)
  if (m) return `${m[1]}/${m[2]}/${m[3]}`
  return raw.split(' - ')[0] ?? raw
}

function TeamFilter({
  teams,
  value,
  onChange,
}: {
  teams: string[]
  value: string
  onChange: (t: string) => void
}) {
  return (
    <Field label="Equipo">
      <Select value={value} onChange={e => onChange(e.target.value)}
        options={[{ value: '', label: 'Todos los equipos' }, ...teams.map(t => ({ value: t, label: t }))]} />
    </Field>
  )
}

function MatchSelector({
  matches,
  selectedId,
  onSelect,
}: {
  matches: MatchSummary[]
  selectedId: string | number | null
  onSelect: (id: string | number | null) => void
}) {
  return (
    <Field label="Partido">
      <Select
        value={selectedId ?? ''}
        onChange={e => onSelect(matches.find(m => String(m.match_id) === e.target.value)?.match_id ?? null)}      // its id as it is: a number in FEB, a text in FBCYL (#1429)
        options={[
          { value: '', label: '— Selecciona un partido —' },
          ...matches.map(m => ({ value: String(m.match_id), label: `${formatDate(m.date)} · ${m.home_team} ${m.home_score}–${m.away_score} ${m.away_team}` })),
        ]}
      />
    </Field>
  )
}

// ---------------------------------------------------------------------------
// Page
// ---------------------------------------------------------------------------

export default function MatchAnalysisPage() {
  const { collection } = useCollection()
  const [selectedId, setSelectedId] = useState<string | number | null>(null)
  const [teamFilter, setTeamFilter] = useState<string>('')
  const exportRef = useRef<HTMLDivElement>(null)

  // Match list
  const { data: matches = [], isLoading: loadingList, isError: errorList } = useQuery({
    queryKey: ['match-list', collection?.name],
    queryFn: () => getMatchList(collection!.name),
    enabled: Boolean(collection),
    staleTime: 5 * 60_000,
  })

  // Match analysis
  const {
    data: analysis,
    isLoading: loadingAnalysis,
    isError: errorAnalysis,
  } = useQuery({
    queryKey: ['match-analysis', collection?.name, selectedId],
    queryFn: () => getMatchAnalysis(collection!.name, selectedId!),
    enabled: Boolean(collection && selectedId != null),
    staleTime: 10 * 60_000,
  })

  // Unique sorted team list for the filter dropdown
  const allTeams = [...new Set(matches.flatMap(m => [m.home_team, m.away_team]))].sort()

  // Matches filtered by selected team
  const visibleMatches = teamFilter
    ? matches.filter(m => m.home_team === teamFilter || m.away_team === teamFilter)
    : matches

  const selected = matches.find(m => String(m.match_id) === String(selectedId))

  return (
    <PageTransition>
      <div className="space-y-4">
        {/* Header */}
        <PageHeader title="Análisis de Partido" subtitle={collection?.label} icon={Swords}
          actions={analysis && (
            <ExportButton
              filename={`analisis_partido_${selected ? `${selected.home_team}_vs_${selected.away_team}` : selectedId}`}
              csvData={analysis.comparison.map(r => ({ stat: r.label, [analysis.home.team_name]: r.home_value, [analysis.away.team_name]: r.away_value }))}
              csvHeaders={[
                { key: 'stat', label: 'Estadística' },
                { key: analysis.home.team_name, label: analysis.home.team_name },
                { key: analysis.away.team_name, label: analysis.away.team_name },
              ]}
              captureRef={exportRef}
              pdfTitle={selected ? `${selected.home_team} ${selected.home_score}–${selected.away_score} ${selected.away_team}` : 'Análisis de Partido'}
            />
          )} />

        {/* Collection guard */}
        {!collection && (
          <div className="card p-10 text-center">
            <p className="text-ink-muted text-sm">Selecciona una colección para continuar.</p>
          </div>
        )}

        {collection && (
          <div className="space-y-4">
            {/* Selector */}
            {loadingList && (
              <div className="h-10 rounded-lg bg-line/40 animate-pulse" />
            )}
            {errorList && (
              <p className="text-sm text-bad">Error al cargar partidos.</p>
            )}
            {!loadingList && !errorList && (
              <div className="grid grid-cols-[1fr_2fr] gap-2">
                <TeamFilter
                  teams={allTeams}
                  value={teamFilter}
                  onChange={t => {
                    setTeamFilter(t)
                    setSelectedId(null)
                  }}
                />
                <MatchSelector
                  matches={visibleMatches}
                  selectedId={selectedId}
                  onSelect={setSelectedId}
                />
              </div>
            )}

            {/* Meta info */}
            {selected && (
              <p className="text-xs text-ink-faint">
                {selected.venue && <>{selected.venue} · </>}
                {formatDate(selected.date)}
              </p>
            )}

            {/* Loading analysis */}
            {loadingAnalysis && selectedId != null && (
              <div className="space-y-2">
                {[1, 2, 3, 4].map(i => (
                  <div key={i} className="h-10 rounded bg-line/40 animate-pulse" />
                ))}
              </div>
            )}

            {/* Error */}
            {errorAnalysis && (
              <p className="text-sm text-bad">Partido no encontrado.</p>
            )}

            {/* Scoreboard + table */}
            {analysis && !loadingAnalysis && (
              <div className="space-y-4" ref={exportRef}>
                <Scoreboard
                  home={analysis.home.team_name}
                  away={analysis.away.team_name}
                  homeScore={analysis.home.pts as number ?? 0}
                  awayScore={analysis.away.pts as number ?? 0}
                />
                <ComparisonTable
                  rows={analysis.comparison}
                  homeName={analysis.home.team_name}
                  awayName={analysis.away.team_name}
                />
              </div>
            )}

            {/* Empty state */}
            {!selectedId && !loadingList && matches.length > 0 && (
              <div className="card p-10 text-center">
                <Swords className="w-8 h-8 text-ink-faint opacity-40 mx-auto mb-2" />
                <p className="text-sm text-ink-muted">Selecciona un partido para ver el análisis comparativo.</p>
              </div>
            )}

            {!loadingList && matches.length === 0 && (
              <div className="card p-10 text-center">
                <p className="text-sm text-ink-muted">No hay partidos en esta colección.</p>
              </div>
            )}
          </div>
        )}
      </div>
    </PageTransition>
  )
}
