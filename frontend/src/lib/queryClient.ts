/** The cache of what the pages of the two webs (Analytics and Talent) read, and what they do with a read that fails (#1432). */
import { QueryClient } from '@tanstack/react-query'
import { isNotPublished } from '@/datasource/resolve'

export const createQueryClient = (): QueryClient => new QueryClient({
  defaultOptions: {
    queries: {
      retry: (failures, error) => !isNotPublished(error) && failures < 1,        // what is not published will not be there by asking again
      staleTime: 5 * 60_000,
      // Without a connection the default is to wait for it in silence, with the page as if there was no data. The read is tried: the browser may keep the file, and otherwise the page says it failed.
      networkMode: 'always',
      refetchOnReconnect: true,                                                  // `always` turns it off: what failed comes by itself when the connection is back
    },
  },
})
