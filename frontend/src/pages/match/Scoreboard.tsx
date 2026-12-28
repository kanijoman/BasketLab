/** The score of a match: a row for each team where two names and the points do not fit side by side (#1428), and face to face from 1024 px (at 768 the sidebar leaves less room than a big phone has). */
import { cn } from '@/lib/utils'

function Side({ name, score, wins, label, away = false }: { name: string; score: number; wins: boolean; label: string; away?: boolean }) {
  const ink = wins ? 'text-ink' : 'text-ink-muted'
  return (
    <div className={cn('flex min-w-0 items-center justify-between gap-3 lg:flex-1', away && 'lg:flex-row-reverse lg:text-right')}>
      <div className="min-w-0">
        <p className={cn('break-words text-base font-bold leading-tight sm:text-lg', ink)}>{name}</p>
        <p className="mt-0.5 text-xs text-ink-faint">{label}</p>
      </div>
      <span className={cn('shrink-0 text-4xl font-black tabular-nums', ink)}>{score}</span>
    </div>
  )
}

export default function Scoreboard({ home, away, homeScore, awayScore }: { home: string; away: string; homeScore: number; awayScore: number }) {
  return (
    <div className="card flex flex-col gap-3 p-4 sm:p-6 lg:flex-row lg:items-center">
      <Side name={home} score={homeScore} wins={homeScore > awayScore} label="Local" />
      <span aria-hidden="true" className="hidden text-xl font-bold text-ink-faint lg:inline">–</span>
      <Side name={away} score={awayScore} wins={awayScore > homeScore} label="Visitante" away />
    </div>
  )
}
