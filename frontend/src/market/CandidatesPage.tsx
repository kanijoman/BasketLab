// The candidates of the staff (#1319, phase 2 of the business plan): who they follow for a signing, who they discarded and a note, from the search or the profile to the comparator and, later, the report
// of the sporting meeting (#1320). The rules are in `candidates.ts`; the list is kept in THIS browser (`candidatesMemory.ts`: no accounts yet, decision 6 of the plan) and the page says so. Each candidate is
// read from the published data (`usePersonRows`, only the competitions where he plays): his name, position and how far it can be trusted, age, team and competition.
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowDown, ArrowUp, FileText, Scale, Search, Trash2, UserCheck } from 'lucide-react'
import Badge from '@/components/ui/Badge'
import Button, { IconButton } from '@/components/ui/Button'
import Checkbox from '@/components/ui/Checkbox'
import EmptyState from '@/components/ui/EmptyState'
import { Field, Input } from '@/components/ui/Field'
import PageHeader from '@/components/ui/PageHeader'
import Spinner from '@/components/ui/Spinner'
import { bioOf, personRows } from './player'
import { TRUST_LABEL } from './bioTrust'
import { canonicalCandidates, candidateIds, MAX_CANDIDATES, MAX_NOTE, type Candidate } from './candidates'
import { useCandidates } from './candidatesStore'
import { MAX_COMPARED, toggleCompare } from './compare'
import type { SearchRow } from './search'
import { usePersonRows } from './usePersonRows'

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`

/** The row that speaks for a person: his latest season, and in it the one with most minutes. */
const latestOf = (rows: SearchRow[]): SearchRow | undefined => [...rows].sort((a, b) => Number(b.season) - Number(a.season) || b.minutes - a.minutes || a.team_id.localeCompare(b.team_id))[0]

function Facts({ rows }: { rows: SearchRow[] }) {
  const main = latestOf(rows)
  if (!main) return <p className="text-sm text-ink-muted">Sin datos publicados: no está en ninguna competición de los datos.</p>
  const bio = bioOf(rows)
  const position = bio.position
  const trust = position.trust ? TRUST_LABEL[position.trust] : null
  const missing = bio.missing.filter(m => m !== 'posición')
  return (
    <div className="space-y-0.5 text-sm text-ink-muted">
      <p>{main.team_name} · {main.competition} · {main.season_label}</p>
      <p>
        {main.age !== null && main.age !== undefined ? `${main.age} años` : 'Edad sin dato'}
        {' · '}{position.value ?? 'Posición sin dato'}
        {trust && position.value && <span className="ml-1 text-xs text-ink-faint" title={trust.title}>({trust.text})</span>}
        {bio.height.value !== null && <> · {bio.height.value} cm</>}
      </p>
      {missing.length > 0 && <p className="text-xs text-ink-faint">Datos incompletos: {missing.join(', ')}.</p>}
    </div>
  )
}

interface RowProps {
  candidate: Candidate
  name: string
  rows: SearchRow[]
  first: boolean
  last: boolean
  chosen: boolean
  canChoose: boolean
  onChoose: () => void
  actions: ReturnType<typeof useCandidates>
}

function CandidateRow({ candidate, name, rows, first, last, chosen, canChoose, onChoose, actions }: RowProps) {
  const discarded = candidate.status === 'discarded'
  const known = rows.length > 0
  return (
    <li className={`space-y-2 rounded-card border border-line bg-surface p-3 sm:p-4 ${discarded ? 'opacity-75' : ''}`}>
      <div className="flex flex-wrap items-start gap-x-3 gap-y-1">
        {known && <Checkbox label={<span className="sr-only">Comparar a {name}</span>} checked={chosen} disabled={!chosen && !canChoose} title={!chosen && !canChoose ? `Máximo ${MAX_COMPARED} jugadores` : 'Elegir para comparar'} onChange={onChoose} />}
        <div className="min-w-0 flex-1">
          <p className="flex flex-wrap items-center gap-2">
            {known ? <Link to={`/jugador/${encodeURIComponent(candidate.id)}`} className="font-medium text-accent-text hover:underline">{name}</Link> : <span className="font-medium text-ink">{name}</span>}
            {discarded && <Badge tone="neutral">Descartado</Badge>}
          </p>
          <Facts rows={rows} />
        </div>
        <div className="flex items-center gap-1">
          <IconButton icon={ArrowUp} label={`Subir a ${name}`} size="sm" disabled={first} onClick={() => actions.move(candidate.id, -1)} />
          <IconButton icon={ArrowDown} label={`Bajar a ${name}`} size="sm" disabled={last} onClick={() => actions.move(candidate.id, 1)} />
          <IconButton icon={Trash2} label={`Quitar a ${name} de la lista`} size="sm" onClick={() => actions.remove(candidate.id)} />
        </div>
      </div>
      <div className="flex flex-wrap items-end gap-3">
        <div className="min-w-[12rem] flex-1">
          <Field label={<span className="sr-only">Nota sobre {name}</span>} hint={undefined}>
            <Input value={candidate.note} maxLength={MAX_NOTE} placeholder="Una nota para ti (máx. 280 caracteres)" onChange={e => actions.note(candidate.id, e.target.value)} onBlur={() => actions.tidy(candidate.id)} />
          </Field>
        </div>
        {discarded
          ? <Button variant="secondary" size="sm" aria-label={`Volver a seguir a ${name}`} onClick={() => actions.status(candidate.id, 'following')}>Volver a seguir</Button>
          : <Button variant="secondary" size="sm" aria-label={`Descartar a ${name}`} onClick={() => actions.status(candidate.id, 'discarded')}>Descartar</Button>}
      </div>
    </li>
  )
}

export default function CandidatesPage() {
  const actions = useCandidates()
  const { list, replace } = actions
  const { identities, where, loaded, rows, manifest } = usePersonRows(candidateIds(list))
  const links = useMemo(() => identities.data?.links ?? {}, [identities.data])
  const shown = useMemo(() => canonicalCandidates(list, links), [list, links])
  useEffect(() => { if (shown.length !== list.length || shown.some((c, i) => c.id !== list[i].id)) replace(shown) }, [shown, list, replace])          // a person added by two of his ids is one
  const [hideDiscarded, setHideDiscarded] = useState(false)
  const [chosen, setChosen] = useState<string[]>([])
  const visible = hideDiscarded ? shown.filter(c => c.status !== 'discarded') : shown
  const hidden = shown.length - visible.length
  const loading = list.length > 0 && (manifest.isLoading || identities.isLoading || where.some(q => q.isLoading) || loaded.some(q => q.isLoading))
  const chosenHere = chosen.filter(id => shown.some(c => c.id === id))
  const names = useMemo(() => new Map(shown.map(c => { const mine = personRows(rows, c.id); const r = latestOf(mine); return [c.id, r ? (r.full_name ?? r.name) : c.id] as const })), [shown, rows])

  return (
    <div className="mx-auto w-full max-w-4xl space-y-4 p-4 sm:p-6">
      <PageHeader title="Candidatos" subtitle="A quién sigues para un fichaje: tu lista, tus notas y tu decisión. Se guarda en este navegador: no se comparte con otras personas ni con otros dispositivos." />
      {list.length === 0 ? (
        <EmptyState icon={UserCheck} title="Todavía no sigues a nadie" description="Desde el buscador o desde la ficha de un jugador, pulsa «Seguir» y aparecerá aquí, con tus notas." action={<Link to="/" className="btn-primary inline-flex items-center gap-1.5 text-sm"><Search className="h-4 w-4" aria-hidden="true" />Ir al buscador</Link>} />
      ) : loading ? (
        <div className="flex justify-center p-8"><Spinner size="lg" label="Cargando candidatos" /></div>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <p className="text-sm text-ink-muted" aria-live="polite">
              {plural(shown.length, 'candidato', 'candidatos')}{shown.length >= MAX_CANDIDATES && ` (el máximo: quita a alguien para añadir a otro)`}
              {hidden > 0 && ` · ${plural(hidden, 'descartado oculto', 'descartados ocultos')}`}
            </p>
            <Checkbox label="Ocultar descartados" checked={hideDiscarded} onChange={e => setHideDiscarded(e.target.checked)} />
            <Link to="/candidatos/informe" className="btn-secondary inline-flex items-center gap-1.5 text-sm"><FileText className="h-4 w-4" aria-hidden="true" />Informe de fichajes</Link>
            {chosenHere.length >= 2 && (
              <Link to={`/comparar?j=${encodeURIComponent(chosenHere.join(','))}`} className="btn-primary ml-auto inline-flex items-center gap-1.5 text-sm"><Scale className="h-4 w-4" aria-hidden="true" />Comparar {chosenHere.length} jugadores</Link>
            )}
          </div>
          <ul aria-label="Candidatos" className="space-y-3">
            {visible.map((c, i) => (
              <CandidateRow key={c.id} candidate={c} name={names.get(c.id) ?? c.id} rows={personRows(rows, c.id)} first={i === 0} last={i === visible.length - 1}
                chosen={chosenHere.includes(c.id)} canChoose={chosenHere.length < MAX_COMPARED} onChoose={() => setChosen(toggleCompare(chosenHere, c.id))} actions={actions} />
            ))}
          </ul>
        </>
      )}
    </div>
  )
}
