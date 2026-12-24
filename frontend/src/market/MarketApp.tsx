/**
 * BasketLab Talent (epic #872): search, profiling and fit of players of any age and competition.
 *
 * Routes (the pages come with B2–B5):
 *   /                     → the search of players (B3 #879); it also says when no data is published yet
 *   /jugador/:personId    → the profile of a player (B4 #880)
 *   /comparar?j=a,b,c     → the comparator of two or three players (B5 #881)
 * The header has the main navigation (Buscar · Candidatos · Comparar · Mi equipo, #1007, #882, #1319) and, when the server has its routes, the session of the staff (#988).
 *   /candidatos            → the list of people the staff follows, with notes (#1319)
 *   /candidatos/informe    → the report of signings of that list, exportable to PDF (#1320)
 *   /mi-equipo?c=&e=       → the squad of a team, its holes and the searches that would fill them (C1 #882)
 *   /revision              → the links between sources that no automatic rule decided (#980)
 *   /usuarios, /clubes     → who enters with a club, for its administrator, and which clubs there are, for the one of the project (#1395)
 *   /guia                 → what each page is and how to read the data (#1378); the server sends here who comes in for the first time
 *   *   → /
 * Every page with data is behind `AccessGate` (#1375): it draws them while the data can be opened, and says why and what to do when it cannot. The ones that give access and the guide are not: the
 * administrator of a new club invites their people, and they can read what Talent is, before the publication has its key.
 */
import { Navigate, NavLink, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import AccessGate from './AccessGate'
import ReviewQueuePage from './ReviewQueuePage'
import talentMark from '@design/brand/talent-mark.svg'
import BrandLogo from '@/components/BrandLogo'
import ThemeControl from '@/components/ThemeControl'
import CandidatesPage from './CandidatesPage'
import CandidatesReportPage from './CandidatesReportPage'
import ClubsPage from './ClubsPage'
import ComparePage from './ComparePage'
import DataFreshnessNotice from './DataFreshnessNotice'
import GuidePage from './GuidePage'
import MembersPage from './MembersPage'
import MyTeamPage from './MyTeamPage'
import { useCandidates } from './candidatesStore'
import { compareHref } from './compareMemory'
import PlayerPage from './PlayerPage'
import SearchPage from './SearchPage'
import SessionControl, { AccessNotice } from './SessionControl'
import { canManageClub, canModerate, useTalentSession } from './talentSession'

const linkClass = ({ isActive }: { isActive: boolean }) =>
  `rounded-lg px-2.5 py-1.5 text-sm sm:px-3 font-medium transition-colors ${isActive ? 'bg-accent/10 text-accent-text' : 'text-ink-muted hover:bg-surface-raised hover:text-ink'}`

/** The main navigation (#1007): the search and the comparator, the one you are in marked (`aria-current`). The comparator link carries the comparison that was left. Who gives access has their page too (#1395). */
function MainNav({ className = '' }: { className?: string }) {
  const { list } = useCandidates()
  const session = useTalentSession()
  useLocation()                          // the remembered comparison changes with the pages you visit: the link is read again on each one
  return (
    <nav aria-label="Principal" className={`flex flex-wrap items-center gap-1 ${className}`}>
      <NavLink to="/" end className={linkClass}>Buscar</NavLink>
      <NavLink to="/candidatos" className={linkClass}>Candidatos{list.length > 0 && <span className="ml-1 text-xs text-ink-faint">({list.length})</span>}</NavLink>
      <NavLink to={compareHref()} className={linkClass}>Comparar</NavLink>
      <NavLink to="/mi-equipo" className={linkClass}>Mi equipo</NavLink>
      <NavLink to="/revision" className={linkClass}>Revisión</NavLink>
      {canManageClub(session) && <NavLink to="/usuarios" className={linkClass}>Usuarios</NavLink>}
      {canModerate(session) && <NavLink to="/clubes" className={linkClass}>Clubes</NavLink>}
      <NavLink to="/guia" className={linkClass}>Guía</NavLink>
    </nav>
  )
}

export default function MarketApp() {
  return (
    <div className="flex h-full flex-col">
      <a href="#contenido" className="sr-only rounded-lg bg-surface px-3 py-2 text-sm font-medium text-ink shadow-panel focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50">Saltar al contenido</a>
      {/* on a phone the navigation goes under the brand (it does not fit beside it at 320 px); from `sm` it sits beside it */}
      <header className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-line bg-surface px-4 py-2">
        <BrandLogo product="Talent" markSrc={talentMark} />
        <MainNav className="order-3 w-full sm:order-2 sm:ml-3 sm:w-auto" />
        <div className="order-2 ml-auto flex items-center gap-2 sm:order-3"><SessionControl /><ThemeControl /></div>
      </header>
      <main id="contenido" tabIndex={-1} className="min-w-0 flex-1 overflow-y-auto focus:outline-none">
        <DataFreshnessNotice />
        <AccessNotice />
        <Routes>
          <Route path="/usuarios" element={<MembersPage />} />
          <Route path="/clubes" element={<ClubsPage />} />
          <Route path="/guia" element={<GuidePage />} />
          <Route element={<AccessGate><Outlet /></AccessGate>}>
            <Route path="/" element={<SearchPage />} />
            <Route path="/jugador/:personId" element={<PlayerPage />} />
            <Route path="/candidatos" element={<CandidatesPage />} />
            <Route path="/candidatos/informe" element={<CandidatesReportPage />} />
            <Route path="/comparar" element={<ComparePage />} />
            <Route path="/mi-equipo" element={<MyTeamPage />} />
            <Route path="/revision" element={<ReviewQueuePage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </main>
    </div>
  )
}
