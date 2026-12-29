/**
 * What could not be read, said above the page with the way to ask for it again (#1432). It is one for every page (it goes around them in `Layout`): it comes from the queries of the page on the screen, so what did load
 * stays where it is and a new page has it with nothing to do. What is not published is not a failure: the page says that itself.
 */
import { useState, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import Button from '@/components/ui/Button'
import { TONE_PANEL } from '@/components/ui/tone'
import { isFailedRead, LoadFailed, useFailedRead } from '@/lib/loadFailures'

export default function LoadFailures({ children }: { children: ReactNode }) {
  const client = useQueryClient()
  const failed = useFailedRead()
  const [retrying, setRetrying] = useState<string | null>(null)             // what it said when it was pressed: it stays, busy, until the answer comes
  const reason = failed ?? retrying

  async function retry() {
    setRetrying(reason)
    await client.refetchQueries({ predicate: isFailedRead })
    setRetrying(null)
  }

  return (
    <LoadFailed.Provider value={failed !== null}>
      {reason !== null && (
        <div role="alert" className={`mb-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3 py-2 text-sm text-ink ${TONE_PANEL.bad}`}>
          <p>No se han podido cargar todos los datos de esta página. {reason}</p>
          <Button variant="secondary" size="sm" loading={retrying !== null} onClick={() => void retry()}>Reintentar</Button>
        </div>
      )}
      {children}
    </LoadFailed.Provider>
  )
}
