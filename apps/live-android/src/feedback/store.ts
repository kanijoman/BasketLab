/**
 * The alerts the staff dismissed, kept on the device per match (the bin of dismissed alerts: they can be brought back). Since #933 dismissing is the only answer and nothing is exported
 * (decision of 26/11/2026, #1178: no measurement of the staff's feedback); a verdict of before (`seguida`, `ya_hecho`) left on the device is read as none. Times are ISO strings.
 */
import type { Alert } from '../engine/types'

export type Verdict = 'descartada'

export interface FeedbackRecord {
  key: string
  id: string
  severity: string
  category: string
  /** Game-seconds since tip-off when the alert was shown. */
  elapsed: number
  shown_at: string
  verdict: Verdict | null
  decided_at: string | null
}

/** The part of the Web Storage API the store needs (injected in tests). */
export interface StorageLike {
  getItem(key: string): string | null
  setItem(key: string, value: string): void
  removeItem(key: string): void
}

const PREFIX = 'basketlab-live-feedback:'

export function defaultStorage(): StorageLike | null {
  try {
    return typeof localStorage === 'undefined' ? null : localStorage
  } catch {
    return null  // blocked storage (private window, restricted WebView)
  }
}

export class FeedbackStore {
  private readonly items = new Map<string, FeedbackRecord>()

  constructor(
    readonly context: string,
    private readonly storage: StorageLike | null = defaultStorage(),
  ) {
    for (const r of this.read()) this.items.set(r.key, r)
  }

  /** Remembers an alert the moment it is shown; a key already known keeps its first record. */
  register(alert: Alert, elapsed: number, shownAt: string): FeedbackRecord {
    const known = this.items.get(alert.key)
    if (known) return known
    const record: FeedbackRecord = {
      key: alert.key, id: alert.id, severity: alert.severity, category: alert.category,
      elapsed, shown_at: shownAt, verdict: null, decided_at: null,
    }
    this.items.set(record.key, record)
    this.write()
    return record
  }

  setVerdict(key: string, verdict: Verdict | null, decidedAt: string): void {
    const record = this.items.get(key)
    if (!record) return
    this.items.set(key, { ...record, verdict, decided_at: verdict ? decidedAt : null })
    this.write()
  }

  get(key: string): FeedbackRecord | undefined {
    return this.items.get(key)
  }

  /** In the order the alerts were shown. */
  records(): FeedbackRecord[] {
    return [...this.items.values()]
  }

  clear(): void {
    this.items.clear()
    try {
      this.storage?.removeItem(PREFIX + this.context)
    } catch {
      /* nothing to clear */
    }
  }

  private read(): FeedbackRecord[] {
    try {
      const parsed: unknown = JSON.parse(this.storage?.getItem(PREFIX + this.context) ?? '[]')
      if (!Array.isArray(parsed)) return []
      return (parsed as FeedbackRecord[]).filter(r => r && typeof r.key === 'string')
        .map(r => (r.verdict === 'descartada' ? r : { ...r, verdict: null, decided_at: null }))       // an answer of before #933 is no answer now
    } catch {
      return []  // missing, corrupt or unreadable: start empty
    }
  }

  private write(): void {
    try {
      this.storage?.setItem(PREFIX + this.context, JSON.stringify(this.records()))
    } catch {
      /* storage full or unavailable: the history lives on in memory for this session */
    }
  }
}
