// The guide of Talent (#1378): what each page is and how to read the data. Who comes in for the first time with their invitation is sent here by the server (`server/talent/routes.ts`); afterwards it is always in the
// navigation. It has no data of anybody, so it is outside `AccessGate`. The rules it tells (`ENOUGH_MINUTES`, `TRUST_LABEL`) are the ones the pages use, not a copy.
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Search } from 'lucide-react'
import PageHeader from '@/components/ui/PageHeader'
import { TRUST_LABEL } from './bioTrust'
import { compareHref } from './compareMemory'
import { ENOUGH_MINUTES } from './enoughMinutes'
import { canManageClub, canModerate, useTalentSession, type SessionState } from './talentSession'

interface Screen { name: string; to?: string; text: string }
/** The pages in the order of the navigation, with the profile (which has no link of its own) after the search that opens it. */
const screensOf = (session: SessionState | undefined): Screen[] => [
  { name: 'Buscar', to: '/', text: 'Encuentra jugadores por competición, edad, altura, posición, minutos o percentil. Pulsa un nombre para abrir su ficha.' },
  { name: 'La ficha', text: 'Quién es, dónde ha jugado, en qué destaca, desde dónde tira, quién se le parece, si encaja en tu equipo y qué se esperaría de él en otra competición.' },
  { name: 'Candidatos', to: '/candidatos', text: 'Los que sigues para un fichaje, con tus notas, y el informe en PDF para la reunión. La lista se guarda en este navegador: no la ve nadie más.' },
  { name: 'Comparar', to: compareHref(), text: 'Dos o tres jugadores, cifra a cifra.' },
  { name: 'Mi equipo', to: '/mi-equipo', text: 'Elige el tuyo y verás qué le falta a la rotación y con qué búsquedas cubrirlo.' },
  { name: 'Revisión', to: '/revision', text: 'Jugadores de otras fuentes que aún no están unidos a su ficha de FEB. Si sabes quién es alguno, un analista de tu club puede proponerlo.' },
  ...(canManageClub(session) ? [{ name: 'Usuarios', to: '/usuarios', text: 'Invita a la gente de tu club y di qué puede hacer cada persona.' }] : []),
  ...(canModerate(session) ? [{ name: 'Clubes', to: '/clubes', text: 'Da de alta los clubes con acceso a Talent.' }] : []),
]

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section aria-labelledby={id} className="card space-y-3 p-4">
      <h2 id={id} className="text-lg font-semibold text-ink">{title}</h2>
      {children}
    </section>
  )
}
const Term = ({ name, children }: { name: string; children: ReactNode }) => (
  <div>
    <dt className="text-sm font-medium text-ink">{name}</dt>
    <dd className="text-sm text-ink-muted">{children}</dd>
  </div>
)

export default function GuidePage() {
  const session = useTalentSession()
  return (
    <div className="mx-auto w-full max-w-4xl space-y-4 p-4 sm:p-6">
      <PageHeader title="Guía de Talent" subtitle="Qué es cada pantalla y cómo leer los datos, en dos minutos. La tienes siempre en «Guía», en el menú."
        actions={<Link to="/" className="btn-primary inline-flex items-center gap-1.5 text-sm"><Search className="h-4 w-4" aria-hidden="true" />Ir al buscador</Link>} />
      <Section id="guide-screens" title="Qué es cada pantalla">
        <ul aria-label="Pantallas de Talent" className="space-y-2">
          {screensOf(session).map(({ name, to, text }) => (
            <li key={name} className="text-sm text-ink-muted">{to ? <Link to={to} className="font-medium text-accent-text hover:underline">{name}</Link> : <span className="font-medium text-ink">{name}</span>}: {text}</li>
          ))}
        </ul>
      </Section>
      <Section id="guide-read" title="Cómo leer los datos">
        <dl className="space-y-3">
          <Term name="Percentil">Un 80 significa que lo hace mejor que 8 de cada 10 jugadores de su competición esa temporada; el 50 es la mitad. En pérdidas, cuanto más alto, menos balones pierde.</Term>
          <Term name="No se compara entre competiciones">Un 80 en una liga no es un 80 en otra. Para eso está «En otra competición», en la ficha.</Term>
          <Term name="Pocos minutos">Los percentiles se calculan con quienes han jugado lo suficiente: {ENOUGH_MINUTES} Si alguien no llega, la ficha lo avisa y sus percentiles son orientativos.</Term>
          <Term name="Margen del 80 %">Lo que se espera de un jugador en otra competición se da como un margen: de cada diez jugadores así, unos ocho quedarían dentro. Es una estimación, no es una promesa.</Term>
        </dl>
      </Section>
      <Section id="guide-trust" title="Cuánto fiarte de un dato personal">
        <p className="text-sm text-ink-muted">Bajo la altura, la posición o el nacimiento, la ficha dice de dónde sale el dato:</p>
        <dl className="space-y-3">{Object.values(TRUST_LABEL).map(({ text, title }) => <Term key={text} name={text}>{title}.</Term>)}</dl>
        <p className="text-sm text-ink-muted">Una raya (—) quiere decir «sin dato»: nadie lo dice. Nunca es un cero.</p>
      </Section>
    </div>
  )
}
