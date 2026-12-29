/** What a page says when it has nothing to show («Sin datos…», «No hay partidos…»). While something of the page could not be read (#1432) it is not known, and the notice of the shell is the one that speaks. */
import { useContext, type ReactNode } from 'react'
import { LoadFailed } from '@/lib/loadFailures'

export default function NoData({ children }: { children: ReactNode }) {
  return useContext(LoadFailed) ? null : <>{children}</>
}
