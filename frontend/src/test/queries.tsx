/** What a page or a hook that reads the published data needs around it in a test: `render(ui, { wrapper: Queries })`. */
import { useState, type ReactNode } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import LoadFailures from '@/components/LoadFailures'

/** Its own cache of what is read; what fails is not tried again. */
export function Queries({ children }: { children: ReactNode }) {
  const [client] = useState(() => new QueryClient({ defaultOptions: { queries: { retry: false } } }))
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>
}

/** The same with the notice of the shell of the app above it: what could not be read is said there, for every page (#1432). */
export const Shell = ({ children }: { children: ReactNode }) => <Queries><LoadFailures>{children}</LoadFailures></Queries>
