/**
 * Simulación de la liga (issue #850): the final positions of the league, from the matches still to play of the REAL calendar played 10,000 times. A table of what is expected of every team, a heat
 * map of the final positions, the cut lines the reader draws (promotion, play-off and relegation rules change with the competition and the season: none is modelled, and no configuration lives
 * in the repository) and the decisive games of the reader's own team. The own team is the one chosen in the preview; the lines are remembered in this browser only. A competition of groups (FIBA, #1233)
 * is played one group at a time: a selector, which starts on the group of the reader's team.
 */
import { useState, type ReactNode } from 'react'
import { CalendarX2, ListOrdered } from 'lucide-react'
import { leagueRows } from './simulacion/rows'
import type { Cut } from '@/forecast/decisive'
import { confidenceText } from '@/forecast/copy'
import { calendarGroups, groupOf } from '@/forecast/groups'
import { leagueConfidence } from '@/forecast/preview'
import { loadPrefs, savePrefs } from '@/forecast/storage'
import { useForecast } from '@/forecast/useForecast'
import { useSeasonSim } from '@/forecast/useSeasonSim'
import { useCollection } from '@/context/CollectionContext'
import Badge from '@/components/ui/Badge'
import SegmentedControl from '@/components/ui/SegmentedControl'
import EmptyState from '@/components/ui/EmptyState'
import NoData from '@/components/ui/NoData'
import PageHeader from '@/components/ui/PageHeader'
import PageTransition from '@/components/ui/PageTransition'
import Spinner from '@/components/ui/Spinner'
import { Field, Select } from '@/components/ui/Field'
import CutLines from './simulacion/CutLines'
import DecisiveGames from './simulacion/DecisiveGames'
import PositionHeatmap from './simulacion/PositionHeatmap'
import ProjectionTable from './simulacion/ProjectionTable'

export default function SimulacionPage() {
  const { collection } = useCollection()
  const name = collection?.name
  const { model, calendar, inputs, teams, isLoading, error } = useForecast(name)
  const [prefs, setPrefs] = useState(() => (name ? loadPrefs(name) : { cuts: [] as Cut[] }))
  const [chosenGroup, setGroup] = useState<string | null>(null)
  const groups = calendar ? calendarGroups(calendar) : []
  const group = groups.length ? (chosenGroup ?? (prefs.team && calendar ? groupOf(calendar, prefs.team) : null) ?? groups[0]) : null
  const sim = useSeasonSim(model, calendar, inputs, group)

  const header = <PageHeader title="Simulación de la liga" subtitle={collection?.label} icon={ListOrdered} />
  const wrap = (body: ReactNode) => <PageTransition><div className="space-y-5">{header}{body}</div></PageTransition>
  if (isLoading || (!model && !error)) return wrap(<Spinner />)
  if (error) return wrap(<NoData><p role="alert" className="rounded-lg border border-bad/30 bg-bad/10 p-3 text-sm text-bad">{error instanceof Error ? error.message : String(error)}</p></NoData>)
  if (!calendar) return wrap(<EmptyState icon={CalendarX2} title="Esta competición todavía no tiene el calendario publicado." description="La simulación necesita los partidos que quedan por jugar." />)
  if (!sim) return wrap(<Spinner />)

  const save = (change: Partial<typeof prefs>) => { if (name) savePrefs(name, change); setPrefs(p => ({ ...p, ...change })) }
  const chooseTeam = (team: string | undefined) => { save({ team }); setGroup(null) }          // a team takes the page to its group
  const own = prefs.team && sim.teams.includes(prefs.team) ? prefs.team : null
  const rows = leagueRows(sim, prefs.cuts)
  const over = sim.remaining.length === 0
  const confidence = model ? leagueConfidence(model, sim.teams) : null

  return wrap(
    <>
      <p className="text-sm text-ink-muted">
        {over ? 'No quedan partidos por jugar: esta es la clasificación final.' : `Se juegan ${sim.n.toLocaleString('es-ES')} veces los ${sim.remaining.length} partidos que quedan.`}
      </p>
      {!over && confidence && (
        <section aria-label="Confianza de la simulación" className="flex flex-wrap items-start gap-2">
          <Badge tone={confidence.level === 'baja' ? 'warn' : 'ok'}>{confidence.level === 'baja' ? 'Confianza baja' : 'Confianza normal'}</Badge>
          {confidence.reasons.length > 0 && (
            <ul className="text-sm text-ink-muted">{confidence.reasons.map((reason, i) => <li key={i}>{confidenceText(reason)}</li>)}</ul>
          )}
        </section>
      )}
      <p className="text-sm text-ink-muted">No se modelan ascensos, descensos ni playoffs: las reglas cambian con la competición y la temporada. Dibuja tú las líneas de corte que te interesen.</p>
      {calendar.league === 'ncaa' && (
        <p className="text-sm text-ink-muted">
          Es la clasificación de la conferencia: cuenta solo sus partidos de liga entre equipos de la conferencia (temporada regular, sin el torneo de conferencia). La fuerza de cada equipo
          sale de toda la temporada de la División I, no solo de los partidos de la conferencia. Los desempates propios de cada conferencia no se modelan.
        </p>
      )}
      {group && (
        <>
          <SegmentedControl label="Grupo" size="md" value={group} onChange={setGroup} options={groups.map(g => ({ value: g, label: `Grupo ${g}` }))} />
          <p className="text-sm text-ink-muted">
            Cada grupo es una liga aparte: cuenta sus partidos y los resultados arrastrados de la fase anterior entre sus equipos, como hace la FIBA. La fuerza de cada equipo sale de todos los partidos
            de la competición. No se simulan las eliminatorias.
          </p>
        </>
      )}
      {!over && (
        <div className="card flex flex-wrap items-end gap-4 p-4">
          <Field label="Tu equipo">
            <Select aria-label="Tu equipo" value={own ?? (group ? prefs.team ?? '' : '')} onChange={e => chooseTeam(e.target.value || undefined)}>
              <option value="">Ninguno</option>
              {teams.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
            </Select>
          </Field>
          <CutLines cuts={prefs.cuts} teams={sim.teams.length} onChange={cuts => save({ cuts })} />
        </div>
      )}
      <section aria-label="Clasificación" className="space-y-2">
        <h2 className="text-lg font-semibold text-ink">Clasificación proyectada</h2>
        <ProjectionTable rows={rows} cuts={prefs.cuts} ownTeam={own} />
      </section>
      <section aria-label="Puestos finales" className="space-y-2">
        <h2 className="text-lg font-semibold text-ink">Puestos finales</h2>
        <p className="text-xs text-ink-muted">En cada casilla, el porcentaje de temporadas simuladas en que el equipo acaba en ese puesto (1 es el primero).</p>
        <PositionHeatmap sim={sim} rows={rows} />
      </section>
      {!over && own && <DecisiveGames sim={sim} team={own} cut={prefs.cuts[0]} />}
      {!over && !own && !(group && prefs.team && groupOf(calendar, prefs.team)) && <p className="text-sm text-ink-muted">Elige tu equipo para ver los partidos que más le pueden mover en la tabla.</p>}
      <details className="card p-4 text-sm text-ink-muted">
        <summary className="cursor-pointer font-medium text-ink">Cómo se calcula</summary>
        <div className="mt-2 space-y-2">
          <p>Cada equipo tiene una puntuación que se actualiza con los resultados de la competición (contando también los que el calendario ya tiene aunque aún no estén en las estadísticas), con su margen de error. En las ligas de FEB, cada equipo empieza la temporada con lo que valió la anterior (los ascendidos, descendidos y recién llegados, con la media de los de su tipo cuando hay datos suficientes); en las demás competiciones, desde cero. En cada temporada simulada se sortea la fuerza real de cada equipo dentro de ese margen y, desde ella, el resultado de cada partido que queda, con la ventaja de campo de la competición.</p>
          <p>La clasificación se ordena por victorias; si hay empate se aplica el Anexo D de la FIBA: los partidos entre los empatados (victorias, diferencia de puntos y puntos a favor) y, si un subgrupo sigue empatado, lo mismo solo con los partidos de ese subgrupo; después la diferencia de puntos de toda la liga y, si aún no se distinguen, un sorteo. En las temporadas simuladas solo se sortea el margen de cada partido, así que los puntos a favor no desempatan.</p>
          <p>Las líneas de corte no se guardan en el repositorio: se recuerdan solo en este navegador.</p>
        </div>
      </details>
    </>,
  )
}
