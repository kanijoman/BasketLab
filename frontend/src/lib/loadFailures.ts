/** What the page on the screen could not read (#1432), from the cache of the queries: no page has to look after it. The shell says it (`components/LoadFailures`). */
import { createContext, useCallback, useSyncExternalStore } from 'react'
import { notifyManager, useQueryClient, type Query } from '@tanstack/react-query'
import { ScopedAccessError } from '@live-package/crypto'
import { DataUnavailable, isNotPublished } from '@/datasource/resolve'

/** A read the page is waiting for that failed and left it with nothing to show. Not what is not published, nor what the reader has no key for: the page says those. */
export const isFailedRead = (query: Query): boolean => {
  const { status, data, error } = query.state
  return status === 'error' && data === undefined && query.isActive() && !isNotPublished(error) && !(error instanceof ScopedAccessError)
}

/** Why the first of them failed, in words of the reader (empty when it was an error that is not written for them), or `null` when nothing did. */
export function useFailedRead(): string | null {
  const cache = useQueryClient().getQueryCache()
  return useSyncExternalStore(
    useCallback(changed => cache.subscribe(notifyManager.batchCalls(changed)), [cache]),
    () => {
      const failed = cache.getAll().find(isFailedRead)
      if (!failed) return null
      return failed.state.error instanceof DataUnavailable ? failed.state.error.message : ''
    },
  )
}

/** Whether the shell is saying so: what a page has nothing to show of is then not known, and it must not say there is none (`components/ui/NoData`). */
export const LoadFailed = createContext(false)
