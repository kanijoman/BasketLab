// The report of signings (#1320, phase 2 of the business plan): ONE document for the sporting meeting, from the list of candidates, in the order of the list. A cover (date, sources of the data, the team of «Mi equipo»
// and the holes it looks to fill) and a section per candidate: photo, personal data with how far each can be trusted, per-40 stats with the percentile in HIS competition, the fit with the team, what he would do in the competition
// of the team (a range, never a promise) and the note of the club. It is exported with the same PDF generator as the profile and the comparator (`ExportButton` over the capture); the content of two runs is the same (the date is `now`).
import { useMemo, useRef } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import Badge from '@/components/ui/Badge'
import EmptyState from '@/components/ui/EmptyState'
import ExportButton from '@/components/ui/ExportButton'
import PageHeader from '@/components/ui/PageHeader'
import PlayerPhoto from '@/components/ui/PlayerPhoto'
import Spinner from '@/components/ui/Spinner'
import { playerPhotoUrl } from '@/lib/playerPhoto'
import { imageDataUrl } from '@/webdata/media'
import { fitSentence, NO_DATA, sourcesLine, statLines } from './candidatesReport'
import { canonicalCandidates, candidateIds } from './candidates'
import { useCandidates } from './candidatesStore'
import { loadPersonPhoto, loadTalentFreshness, type TalentCompetitionEntry } from './data'
import { estimateFromDocument, historyOf } from './equivalence'
import { fitTranslated } from './fitTranslated'
import { AXES, axisCoverage } from './myTeam'
import { TRUST_LABEL } from './bioTrust'
import { bioOf, personRows, RADAR_AXES } from './player'
import type { SearchRow } from './search'
import { useMyTeam } from './useMyTeam'
import { usePersonRows } from './usePersonRows'

const latestOf = (rows: SearchRow[]): SearchRow | undefined => [...rows].sort((a, b) => Number(b.season) - Number(a.season) || b.minutes - a.minutes || a.team_id.localeCompare(b.team_id))[0]
const dmy = (ms: number) => { const d = new Date(ms); return `${String(d.getUTCDate()).padStart(2, '0')}/${String(d.getUTCMonth() + 1).padStart(2, '0')}/${d.getUTCFullYear()}` }
const placeOf = (node: string) => node.split('|')[2]
const names = (keys: string[]) => keys.map(k => AXES.find(a => a.key === k)?.label.toLowerCase() ?? k).join(', ')

function Photo({ id, name }: { id: string; name: string }) {
  const { data: photo = null } = useQuery({ queryKey: ['talent-person-photo', id], queryFn: async () => imageDataUrl(await loadPersonPhoto(id).catch(() => null)) })
  return <PlayerPhoto name={name} src={photo ?? playerPhotoUrl(id)} size={56} />
}

interface SectionProps { index: number; id: string; note: string; rows: SearchRow[]; team: ReturnType<typeof useMyTeam>; entries: TalentCompetitionEntry[] }

function Section({ index, id, note, rows, team, entries }: SectionProps) {
  const main = latestOf(rows)
  const bio = main ? bioOf(rows) : null
  const name = main ? (bio?.name ?? main.name) : id
  const history = useMemo(() => {
    const byKey = new Map(entries.map(e => [e.key, e]))
    return historyOf(rows.flatMap(r => { const e = byKey.get(r.comp_key); return e ? [{ entry: e, row: r }] : [] }))
  }, [rows, entries])
  const result = main && team.chosen && team.team ? fitTranslated(team.rotation, main, team.chosen.comp, team.node, team.equivalences.data, history) : null
  const estimate = main && team.node && team.equivalences.data && main.comp_key !== team.chosen?.comp ? estimateFromDocument(team.equivalences.data, history, team.node) : null
  return (
    <section aria-label={`Candidato ${index}: ${name}`} className="space-y-3 rounded-card border border-line bg-surface p-4" data-pdf-break>
      <div className="flex items-center gap-3">
        <Photo id={id} name={name} />
        <div className="min-w-0 flex-1">
          <h3 className="font-semibold text-ink">{name}</h3>
          {main ? <p className="text-sm text-ink-muted">{main.team_name} · {main.competition} · {main.season_label}</p> : <p className="text-sm text-ink-muted">Sin datos publicados: no está en ninguna competición de los datos.</p>}
        </div>
      </div>
      {main && bio && (
        <>
          <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-sm sm:grid-cols-4">
            {([['Edad (31/12)', main.age === null || main.age === undefined ? null : `${main.age} años`, undefined], ['Posición', bio.position.value, bio.position.trust], ['Altura', bio.height.value === null ? null : `${bio.height.value} cm`, bio.height.trust], ['Nacimiento', bio.birth.value, bio.birth.trust]] as const).map(([label, value, trust]) => (
              <div key={label}>
                <dt className="text-xs text-ink-muted">{label}</dt>
                <dd className="text-ink">{value ?? NO_DATA}{value && trust && <span className="ml-1 text-xs text-ink-faint">({TRUST_LABEL[trust].text})</span>}</dd>
              </div>
            ))}
          </dl>
          <table aria-label={`Estadísticas de ${name}`} className="w-full border-collapse text-sm">
            <thead><tr className="text-left text-xs text-ink-muted"><th scope="col" className="py-1 pr-2 font-medium">Por 40 min</th><th scope="col" className="py-1 pr-2 font-medium">Valor</th><th scope="col" className="py-1 font-medium">Percentil en su competición</th></tr></thead>
            <tbody>
              {statLines(main).map(l => (
                <tr key={l.key} className="border-t border-line/50">
                  <th scope="row" className="py-1 pr-2 text-left font-normal text-ink-muted">{l.label}</th>
                  <td className="py-1 pr-2 tabular-nums text-ink">{l.value}</td>
                  <td className="py-1 tabular-nums text-ink">{l.pct === null ? NO_DATA : Math.round(l.pct)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="text-sm text-ink"><span className="font-medium">Encaje: </span>{fitSentence(result?.fit ?? null, team.team?.team_name ?? null)}</p>
          {result?.translated && <p className="text-xs text-ink-muted">Percentiles traducidos a {placeOf(result.translated.to)} (margen del 80 %).{result.indicative && <> <Badge tone="warn">Orientativo</Badge></>}</p>}
          {estimate && team.node && (
            <p className="text-sm text-ink-muted"><span className="font-medium text-ink">En {placeOf(team.node)}: </span>{RADAR_AXES.map((a, i) => `${a.label} ${Math.round(estimate[i].pct_lo)}–${Math.round(estimate[i].pct_hi)}`).join(' · ')}. Es un margen del 80 %, no una promesa.</p>
          )}
          {!estimate && team.chosen && main.comp_key !== team.chosen.comp && <p className="text-sm text-ink-muted">En {team.node ? placeOf(team.node) : 'la competición de tu equipo'}: sin traducción (no hay equivalencia para su competición).</p>}
        </>
      )}
      {note && <p className="whitespace-pre-wrap rounded-lg bg-surface-raised p-2 text-sm text-ink"><span className="font-medium">Nota del club: </span>{note}</p>}
    </section>
  )
}

export default function CandidatesReportPage({ now }: { now?: number }) {
  const { list } = useCandidates()
  const { identities, rows, where, loaded, manifest } = usePersonRows(candidateIds(list))
  const team = useMyTeam()
  const freshness = useQuery({ queryKey: ['talent-freshness'], queryFn: loadTalentFreshness, staleTime: 5 * 60_000, retry: false })
  const captureRef = useRef<HTMLDivElement>(null)
  const links = useMemo(() => identities.data?.links ?? {}, [identities.data])
  const shown = useMemo(() => canonicalCandidates(list, links), [list, links])
  const included = shown.filter(c => c.status === 'following')
  const discarded = shown.length - included.length
  const loading = list.length > 0 && (manifest.isLoading || identities.isLoading || team.loading || where.some(q => q.isLoading) || loaded.some(q => q.isLoading))
  const holes = useMemo(() => axisCoverage(team.rotation).filter(a => a.hole).map(a => a.key), [team.rotation])
  const date = dmy(now ?? Date.now())
  return (
    <div className="mx-auto w-full max-w-4xl space-y-4 p-4 sm:p-6">
      <div className="flex flex-wrap items-start gap-3">
        <PageHeader className="min-w-0 flex-1" title="Informe de fichajes" subtitle="Un solo documento para la reunión deportiva, en el orden de tu lista de candidatos." />
        {included.length > 0 && !loading && <ExportButton filename={`informe-fichajes-${date.split('/').reverse().join('-')}`} pdfTitle="Informe de fichajes" captureRef={captureRef} />}
      </div>
      <p className="text-sm"><Link to="/candidatos" className="font-medium text-accent-text hover:underline">Volver a candidatos</Link></p>
      {included.length === 0 ? (
        <EmptyState title="No hay candidatos que informar" description={`Nada que incluir${discarded > 0 ? `: ${discarded === 1 ? 'el único está descartado' : 'todos están descartados'}` : ''}. Sigue a alguien desde el buscador o su ficha.`} />
      ) : loading ? (
        <div className="flex justify-center p-8"><Spinner size="lg" label="Preparando el informe" /></div>
      ) : (
        <div ref={captureRef} data-report className="space-y-4 bg-canvas">
          <div className="space-y-1">
            <h2 className="text-xl font-semibold text-ink">Informe de fichajes</h2>
            <p className="text-sm text-ink-muted">{date} · Datos: {sourcesLine(freshness.data ?? [])}</p>
            {team.chosen && team.team
              ? <>
                  <p className="text-sm text-ink">Equipo: <span className="font-medium">{team.team.team_name}</span> ({team.entry?.season_label} · {team.entry?.competition_label ?? team.entry?.competition})</p>
                  <p className="text-sm text-ink">Huecos que busca cubrir: <span className="font-medium">{holes.length ? names(holes) : 'ninguno'}</span></p>
                </>
              : <p className="text-sm text-ink-muted">No has elegido tu equipo en «Mi equipo»: el informe no valora el encaje.</p>}
            <p className="text-sm text-ink-muted">{included.length === 1 ? '1 candidato' : `${included.length} candidatos`}{discarded > 0 && ` · ${discarded} descartado${discarded === 1 ? '' : 's'} no incluido${discarded === 1 ? '' : 's'}`}</p>
          </div>
          {included.map((c, i) => <Section key={c.id} index={i + 1} id={c.id} note={c.note} rows={personRows(rows, c.id)} team={team} entries={manifest.data ?? []} />)}
          <p className="text-xs text-ink-muted">Es información para el staff, no una orden de fichar. Los percentiles son los de cada jugador en su competición.</p>
        </div>
      )}
    </div>
  )
}
