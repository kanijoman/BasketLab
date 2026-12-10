// «Cómo leerlo» (#1321): a brief help folded in a card, for who does not know the model. Native `<details>`: keyboard and screen readers for free.
import type { ReactNode } from 'react'

export default function HowToRead({ children }: { children: ReactNode }) {
  return (
    <details className="mt-3 rounded-lg border border-line bg-surface-raised px-3 py-2 text-sm text-ink-muted">
      <summary className="cursor-pointer font-medium text-ink">Cómo leerlo</summary>
      <div className="mt-2 space-y-2">{children}</div>
    </details>
  )
}
