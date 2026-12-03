/**
 * The discreet notice of Talent about its data (#1251): «Datos de FEB y FBCYL del 01/12: la última actualización falló.». It sits under the header, above every page, and says something only when the refresh
 * of the archive Talent publishes from failed on its last run or its last good data is more than a day and a half old (`lib/sourceFreshness`); with nothing to say, or with no way to know, it says nothing and
 * breaks nothing. Same tone as the one of Analytics: `warn`, the one of borderline data (docs/UI.md).
 */
import { useQuery } from '@tanstack/react-query'
import { TONE_PANEL } from '@/components/ui/tone'
import { freshnessNotices } from '@/lib/sourceFreshness'
import { loadTalentFreshness } from './data'

interface Props {
  /** The moment to compare with (tests); now by default. */
  now?: number
}

export default function DataFreshnessNotice({ now }: Props) {
  const { data = [] } = useQuery({ queryKey: ['talent-freshness'], queryFn: loadTalentFreshness, staleTime: 5 * 60_000, retry: false })
  const notices = freshnessNotices(data, now ?? Date.now())
  return notices.length ? <div className="space-y-1 px-4 pt-3">{notices.map(text => <p key={text} role="status" className={`rounded-lg border px-3 py-2 text-sm text-ink ${TONE_PANEL.warn}`}>{text}</p>)}</div> : null
}
