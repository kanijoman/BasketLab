// The fit of the player of the profile with the team of «Mi equipo» (C2, #883): complements, collides, whom he would replace and the holes of the team with and without him. The team is the one
// remembered in this browser (`myTeamMemory.ts`); its rows are the ones of the search (same key and cache). The rules are in `fit.ts`; the percentiles are each player's in HIS competition.
import { useMemo } from 'react'
import { Link } from 'react-router-dom'
import Badge from '@/components/ui/Badge'
import Card from '@/components/ui/Card'
import Spinner from '@/components/ui/Spinner'
import type { TalentCompetitionEntry } from './data'
import { historyOf } from './equivalence'
import { SUBSTITUTE_SIMILARITY, type Fit } from './fit'
import { fitTranslated, type Translated } from './fitTranslated'
import { COVER_PCT, MIN_ROTATION, AXES } from './myTeam'
import type { SearchRow } from './search'
import HowToRead from './HowToRead'
import { useMyTeam } from './useMyTeam'

const REASON = {
  'no-profile': 'Sin encaje: este jugador está sin perfil en esta competición.',
  'few-minutes': 'Sin encaje: este jugador no tiene minutos suficientes en esta competición y su perfil sería orientativo.',
  'small-rotation': `Todavía no se puede decir: la rotación del equipo tiene menos de ${MIN_ROTATION} jugadores.`,
  'in-team': 'Este jugador ya está en este equipo.',
} as const
const names = (keys: string[]) => keys.map(k => AXES.find(a => a.key === k)?.label.toLowerCase() ?? k).join(', ')
const nameOf = (r: SearchRow) => r.full_name ?? r.name

function Verdict({ fit, team }: { fit: Fit; team: string }) {
  if (fit.verdict === 'complements') return <p className="text-sm text-ink"><Badge tone="ok">Complementa</Badge> A {team} le falta {names(fit.fills.map(a => a.key))}, y él destaca ahí (percentil {COVER_PCT} o más).</p>
  if (fit.verdict === 'collides') return (
    <p className="text-sm text-ink"><Badge tone="warn">Coincide</Badge> Solo destaca en {names(fit.collides.map(c => c.axis.key))}, y {team} ya lo tiene cubierto
      ({fit.collides.map((c, i) => <span key={c.axis.key}>{i > 0 && ', '}<Link to={`/jugador/${encodeURIComponent(c.by.person_id)}`} className="font-medium text-accent-text hover:underline">{nameOf(c.by)}</Link></span>)}).</p>
  )
  return <p className="text-sm text-ink"><Badge tone="neutral">Neutro</Badge> No destaca en ningún eje (percentil {COVER_PCT} o más): ni cubre un hueco de {team} ni coincide con nadie.</p>
}

const placeOf = (node: string) => node.split('|')[2]

/** What was done to the percentiles of a candidate of another competition, and how much of the verdict survives the low end of the range. */
export function Translation({ t, fit, steady, indicative }: { t: Translated; fit: Fit; steady: string[]; indicative: boolean }) {
  const standing = [...fit.fills.map(a => a.key), ...fit.collides.map(c => c.axis.key)]
  return (
    <p className="text-xs text-ink-muted">
      {indicative && <><Badge tone="warn" title="La validación del modelo no cumplió el criterio de publicación">Orientativo</Badge>{' '}</>}
      Es una estimación de cómo rendiría en {placeOf(t.to)}, a partir de {t.seasons === 2 ? 'la media de sus dos últimas temporadas' : 'su última temporada'} en {placeOf(t.from)}; se ha tomado el centro de un margen del 80 %.
      {standing.length > 0 && (steady.length ? <> Aun en el caso menos favorable del margen seguiría destacando en {names(steady)}.</> : <> <Badge tone="warn">Estimación poco fiable</Badge> En el caso menos favorable del margen no destacaría en ninguno de esos rasgos.</>)}
    </p>
  )
}

export function FitDetail({ fit, team }: { fit: Fit; team: string }) {
  if (fit.reason) return <p className="text-sm text-ink-muted">{REASON[fit.reason]}</p>
  const none = 'ninguno'
  return (
    <div className="space-y-3">
      <Verdict fit={fit} team={team} />
      <p className="text-sm text-ink-muted">
        {fit.substitute
          ? <>Se parece a <Link to={`/jugador/${encodeURIComponent(fit.substitute.row.person_id)}`} className="font-medium text-accent-text hover:underline">{nameOf(fit.substitute.row)}</Link> ({Math.round(fit.substitute.similarity)} %): ocuparía su lugar en la rotación.</>
          : `Nadie de la rotación se le parece lo bastante (${SUBSTITUTE_SIMILARITY} % o más): se sumaría a ella.`}
      </p>
      <ul aria-label="Huecos del equipo" className="space-y-1 text-sm">
        <li><span className="text-ink-muted">Huecos ahora:</span> <span className="font-medium text-ink">{fit.holesBefore.length ? names(fit.holesBefore) : none}</span></li>
        <li><span className="text-ink-muted">Huecos con él:</span> <span className="font-medium text-ink">{fit.holesAfter.length ? names(fit.holesAfter) : none}</span></li>
      </ul>
      {fit.opens.length > 0 && <p role="status" className="text-xs text-warn">Ojo: al ocupar el lugar de {fit.replaced ? nameOf(fit.replaced) : 'otro'} se abre un hueco en {names(fit.opens)}.</p>}
    </div>
  )
}

export default function TeamFit({ row, personRows, entries }: { row: SearchRow; personRows: SearchRow[]; entries: TalentCompetitionEntry[] }) {
  const { chosen, entry, team, rotation, node, equivalences, loading } = useMyTeam()
  const history = useMemo(() => { const byKey = new Map(entries.map(e => [e.key, e])); return historyOf(personRows.flatMap(r => { const e = byKey.get(r.comp_key); return e ? [{ entry: e, row: r }] : [] })) }, [personRows, entries])
  const result = useMemo(() => (chosen && team ? fitTranslated(rotation, row, chosen.comp, node, equivalences.data, history) : null),
    [rotation, chosen, team, row, node, equivalences.data, history])
  const fit = result?.fit ?? null
  const toMyTeam = <Link to="/mi-equipo" className="font-medium text-accent-text hover:underline">Mi equipo</Link>
  return (
    <Card id="encaje" title="Encaje con tu equipo">
      {!chosen && <p className="text-sm text-ink-muted">Elige tu equipo en {toMyTeam} para ver cómo encajaría este jugador.</p>}
      {chosen && loading && <Spinner size="sm" label="Calculando el encaje" />}
      {chosen && !loading && !team && <p className="text-sm text-ink-muted">El equipo que elegiste ya no está en los datos publicados: elígelo de nuevo en {toMyTeam}.</p>}
      {chosen && team && fit && (
        <>
          <p className="mb-2 text-xs text-ink-muted">Equipo: <span className="font-medium text-ink">{team.team_name}</span> ({entry?.season_label} · {entry?.competition_label ?? entry?.competition}) · {toMyTeam}</p>
          <FitDetail fit={fit} team={team.team_name} />
          {result?.translated && !fit.reason && <div className="mt-3"><Translation t={result.translated} fit={fit} steady={result.steady} indicative={result.indicative} /></div>}
          <p className="mt-3 text-xs text-ink-muted">
            {result?.translated ? 'Los jugadores del equipo van con sus percentiles; el del candidato es el estimado.' : `Los percentiles son los de cada jugador en su competición${row.comp_key !== chosen.comp ? ': este jugador compite en otra y no hay equivalencia publicada entre las dos, así que no se ha podido estimar cómo rendiría en la de tu equipo y el encaje es orientativo' : ''}.`}
            El perfil que se juzga es el de la temporada elegida arriba. Es información para el staff, no una orden de fichar.
          </p>
        </>
      )}
      <HowToRead>
        <p>Un percentil 80 significa que juega mejor que 8 de cada 10 jugadores de su competición; el 50 es la mitad. Se mide siempre dentro de su competición.</p>
        <p>«Complementa»: a tu equipo le falta ese rasgo y él lo tiene alto. «Coincide»: ya tienes a alguien que lo aporta. «Neutro»: no destaca en ningún rasgo.</p>
        <p>Si viene de otra competición, la cifra es una estimación con un margen, no una promesa; cuando es poco fiable lo dice. Es una ayuda para la conversación, no es una orden de fichar.</p>
      </HowToRead>
    </Card>
  )
}
