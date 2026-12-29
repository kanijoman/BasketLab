/** Shapes produced by src/live_core/session.py (JSON across the Pyodide boundary). */

export interface TeamRef {
  id: string
  name: string
}

export interface SessionMeta {
  package_id: string
  schema_version: number
  /** Short hash of the engine sources that run in the app (see src/live_core/version.py). */
  engine_version?: string
  created_at: string
  collection: string
  season: string
  team: TeamRef
  rival: TeamRef
  /** Local team of the match of the package (null: the first document will say). */
  home_id?: string | null
  /** Win probability of the prior alone, before the first document (issue #1298); null when the package cannot say. */
  preview_win_prob?: WinProb | null
}

export interface ReplayInfo {
  /** Game length in game-seconds (includes overtime). */
  duration: number
  status: string
}

/** A packed real recording loaded for playback (src/live_core/recorded_feed.py). */
export interface RecordingInfo extends ReplayInfo {
  match: string
  frames: number
  /** Seconds in which the first play-by-play line appears: the minutes before are the match waiting to start (issue #346). Absent: 0. */
  start_at?: number
  /** Seconds of the moments in which something new appears in the feed, sorted: the steps of «Siguiente evento» (issue #345). */
  events?: number[]
}

/** One moment of the recording: the engine output, or why there is none (not started yet / FEB answered 404). */
export interface RecordingFrame {
  feed: 'ok' | 'waiting' | 'gap'
  output: EngineOutput | null
}

export type Severity = 'critical' | 'warning' | 'info'

/** What an alert proposes: `sub` (out → in), `timeout` (`left` = timeouts left), `tactic` (`message`, optional target
 *  player); any other `type` is shown by its `message`. */
export interface Proposal {
  type: string
  out_id?: string
  out_name?: string
  in_id?: string
  in_name?: string
  left?: number
  message?: string
  player_id?: string
  player_name?: string
  [key: string]: unknown
}

export interface Alert {
  key: string
  id: string
  severity: Severity
  category: string
  message: string
  evidence: Record<string, unknown>
  proposal: Proposal[]
  rearm_s: number | null
  /** Evaluations in a row the engine needed to see the alert before saying it (1 for most). */
  confirm?: number
}

export interface Snapshot {
  period: number
  /** Seconds left in the period. */
  remaining: number
  /** Game-seconds since tip-off. */
  elapsed: number
  /** The points of the play-by-play. */
  score: Record<string, number>
  /** The points of FEB's header, the score on the court: a basket ahead of `score` until its line arrives; null when the document does not say it, or at 0-0 (#1443). */
  scoreboard?: Record<string, number> | null
  /** Local team (the first of FEB's header): the engine says it because the JSON boundary sorts keys. */
  home_id?: string | null
  teams: Record<string, { name: string; fouls_game: number; stats?: PlayerStats & { tov_team?: number; pts?: number } }>
  /** Every player the engine has seen, with what the box score shows (issue #593). */
  players?: Record<string, SnapshotPlayer>
  /** The last action that changed the box score of someone (#593); null before the first one. */
  last_stat?: LastStat | null
  /** The last line applied: its text, clock and team (the app shows it under the score, #490); null before the first one. */
  last_event?: { kind: string; elapsed: number; text?: string; period?: number; remaining?: number; team_id?: string | null } | null
  /** Exact possessions of the closed possessions and points by origin (live_possessions.py); null without two teams. No alert uses it yet. */
  possessions?: PossessionsSnapshot | null
  /** Who has the ball after the last line (null before the first one or between periods); team_id null = loose ball after a miss. While free throws wait it is the shooter's, with how many
   *  are left for each team and who has it afterwards (null: whoever takes the rebound) (#1446). */
  ball?: { team_id: string | null; since: number; why: string; free_throws?: Record<string, number>; then?: string | null } | null
  [key: string]: unknown
}

/** What a player did in the match so far (the counts of ``LiveGame``). */
export interface PlayerStats {
  fg2m: number; fg2a: number; fg3m: number; fg3a: number; ftm: number; fta: number
  orb: number; drb: number; tov: number; stl: number; ast: number; blk: number
}

/** A player of the snapshot as the box score reads him (issue #593). */
export interface SnapshotPlayer {
  name: string
  team_id: string | null
  on_court: boolean
  /** On court by FORECAST, not by the feed (the package's usual starters, issue #1299): true only until the feed shows the five or a substitution. */
  forecast?: boolean
  /** Seconds played. */
  minutes: number
  pf: number
  pts: number
  /** Plus/minus of the match. */
  pm: number
  /** Jersey number as text, when the box score of the document has it (the FEB feed of a live match does not; the roster of the package says it then, ``BoxscoreEntry.no``). */
  no?: string | null
  /** Fouls drawn. */
  fd: number
  /** Game second she sat down at: only for whoever has played and is on the bench (#1449). */
  left_at?: number
  stats: PlayerStats
}

/** The last action that changed a box score: the columns that changed (``keys``) and, for a foul, who drew it (``also``). ``seq`` grows with every one. */
export interface LastStat {
  seq: number
  player_id: string | null
  team_id: string | null
  keys: string[]
  also: { player_id: string; team_id: string | null; keys: string[] }[]
}

/** The advanced figures of the web, as ``boxscore.build`` says them; null when there is nothing to say yet. */
export const ADVANCED_KEYS = ['usage', 'orating', 'drating', 'net_rtg', 'efg', 'ts', 'ftr', 'three_pr', 'ast_pct', 'tov_pct', 'stl_pct', 'blk_pct', 'drb_pct', 'orb_pct', 'pie'] as const
export type AdvancedKey = typeof ADVANCED_KEYS[number]

/** Per player: the valuation, the advanced figures and how far each column is from his own average, in [-1, 1] with the sign of good. */
export interface BoxscoreEntry {
  /** Jersey number as text (the document's, else the roster's); null when nobody says it. */
  no?: string | null
  val: number
  adv: Record<AdvancedKey, number | null>
  dev: Partial<Record<string, number | null>>
}

export interface PossessionsSnapshot {
  counted: Record<string, number>
  /** Per team: origin of the possession -> counted possessions and points scored in them (``technical`` = technical free throws). */
  origins: Record<string, Record<string, { n: number; pts: number }>>
  quality: { level: 'ok' | 'doubtful' | 'unreliable'; breaks_raw: number; breaks: number; inferred: number; difference: number }
}

/** Game pace (possessions per 40 min), from src/live_core/pace.py. Habits are null in packages that predate them. */
export interface PaceAnalysis {
  reliable: boolean
  possessions: number
  current40: number
  habit_own40: number | null
  habit_rival40: number | null
  /** Current pace minus each team's habitual pace. */
  delta_own: number | null
  delta_rival: number | null
  /** Possessions per team at the end of the game, extrapolating the pace so far over the time left. */
  projected_possessions: number
  sample_games: { own: number | null; rival: number | null }
}

/** Phase of the match and the timeouts each team has left (FIBA budget), from src/live_core/game_context.py + timeouts.py. */
export interface GameContext {
  phase: 'normal' | 'close_late' | 'decided'
  /** Own score minus rival score. */
  margin: number
  /** Seconds left in the current period. */
  remaining_s: number
  timeouts: { own: number; rival: number | null }
}

/** Formación players on court against the competition's minimum, from src/live_core/rules_lineup.py. */
export interface FormationStatus {
  /** Minimum on court at all times (0: the competition has no such rule; the engine then sends nothing). */
  min: number
  /** False when the package has no FEB roster of our team: the lineup is not watched. */
  known: boolean
  on_court: number | null
  /** On-court players the roster does not settle (they get the benefit of the doubt). */
  unknown: number
  /** Own players on court now (5 unless a substitution is in progress). */
  players: number
  /** The same for the rival (issue #322: the rule watches both teams); missing in an engine that predates it. */
  rival?: { known: boolean; on_court: number | null; unknown: number; players: number }
}

/** Win probability of the own team, from src/live_core/win_prob.py (issue #254; experimental in the app, #257). */
export interface WinProb {
  p: number
  /** Expected final margin (own minus rival). */
  projected_margin: number
  sd: number
  poss_remaining: number
  mu_per_100: number
  /** False until the game has enough possessions: the figure rests on the pre-game prior and the score. */
  reliable: boolean
}

/** Where the game is being lost and what can still be won there (issues #256, #1447): the Four Factors, the costliest first, and then the pace. */
export interface WinLever {
  id: 'efg' | 'tov' | 'orb' | 'ftr' | 'pace' | string
  /** Factor levers: the points it has cost so far against the usual level of the matchup. */
  cost_pts?: number
  /** Probability (0-1) that can still be won: the part of a factor's deviation that lasts (none in the free throws), or the pace change. */
  gain: number
  gain_pts: number
  /** Pace only: who is behind wants it faster ('up'), who is ahead slower ('down'). */
  direction?: 'up' | 'down'
  /** Factor levers: whether the game shows it more in our attack or in our defence, against what is usual for the matchup (#586); absent without the team levels. */
  side?: 'attack' | 'defence' | 'both'
  /** Factor levers: the recommender's substitutions for it. */
  proposal?: Proposal[]
}

/** What the engine says of a reading of the FBCYL streaming: the output of the update, or ``stale`` when the reading goes back against the best seen (issue #446) and there is nothing to show. */
export type StreamingOutput = EngineOutput | { stale: true }

/** ``basic``: the match is kept without rebounds, assists, steals, blocks, turnovers or fouls suffered (src/live_core/scoresheet.py, issue #1440); absent with a full one. */
export type Scoresheet = 'basic'

export interface EngineOutput {
  snapshot: Snapshot
  alerts: Alert[]
  analysis: {
    four_factors?: { reliable: boolean; lever?: string | null; [key: string]: unknown }; pace?: PaceAnalysis; context?: GameContext
    formation?: FormationStatus; win_prob?: WinProb; win_levers?: WinLever[]
    /** The box score tab (issue #593): per player, the valuation, the advanced figures and the deviation from his own average. */
    boxscore?: Record<string, BoxscoreEntry>
    /** Deviation of the totals of each team against the rival's, by team id (#699). */
    boxscore_teams?: Record<string, Record<string, number | null>>
    scoresheet?: Scoresheet
  }
  /** Whether the teams of the package are the teams of the match (issue #417); when not, there are no alerts nor analysis. */
  package_match?: { ok: boolean; expected: string[]; found: string[] }
}

/** An alert with the game clock label under which the app showed it ("Q2 05:30"); the unit of the alert log of a match (issue #409). */
export interface LoggedAlert { alert: Alert; at: string }

export interface ReportRun {
  team: 'own' | 'rival'
  start: number
  end: number
  pts: number
  /** Points the other team scored inside the run (at most 2). */
  against: number
  period: number
  clock: string
  score_before: [number, number]
  score_after: [number, number]
  lineup: string[]
  entered: string[]
  left: string[]
  explanation: string
}

export interface ReportPace { per40: number; before40: number | null; own_habit40: number | null; rival_habit40: number | null }
export interface ReportPeriod {
  period: number; label: string; own: number; rival: number; net: number; keys: string[]; adjustments: string[]
  /** Possessions per 40 min of the period, of the game before it and the usual paces (issue #419); null with too little play. */
  pace: ReportPace | null
  pace_text: string
}
export interface ReportLineup { players: string[]; seconds: number; pts_for: number; pts_against: number; net: number }
export interface ReportPlayer { name: string; pm: number; pts: number; minutes: number }
export interface ReportFactors { efg: number; tov: number; orb: number; ftr: number }
export interface ReportAlert {
  key: string
  id: string
  severity: Alert['severity']
  category: string
  message: string
  proposal: string[]
  period: number | null
  clock: string | null
  elapsed: number | null
  score: [number, number] | null
}

/** The post-match report of src/live_core/postmatch.py. */
export interface PostMatchReport {
  version: number
  /** Gender of the competition (`F` / `M`); empty or absent: the neutral masculine (issue #475). */
  gender?: string
  match: {
    own: TeamRef
    rival: TeamRef
    home_id: string | null
    score: { own: number; rival: number }
    result: 'win' | 'loss' | 'tie'
    periods: ReportPeriod[]
  }
  evolution: {
    lead_changes: number
    ties: number
    max_lead: { margin: number; elapsed: number; period?: number }
    max_deficit: { margin: number; elapsed: number; period?: number }
    timeline: [number, number][]
    narrative: string[]
  }
  timeline: [number, [number, number]][]
  runs: ReportRun[]
  lineups: { best: ReportLineup[]; worst: ReportLineup[] }
  players: { top: ReportPlayer[]; bottom: ReportPlayer[] }
  four_factors: { own: ReportFactors; rival: ReportFactors }
  /** With a basic one the turnover and rebound factors say nothing. */
  scoresheet?: Scoresheet
  team: Record<'own' | 'rival', { possessions: number; rating: number; factors: ReportFactors; stats: Record<string, number> }>
  went_well: string[]
  to_improve: string[]
  alerts: ReportAlert[]
}
