// ``decisions/links.json`` as the pipeline reads and writes it (#1369, ``src/market/link_decisions.py``): format 1, the decisions sorted by source, external id, FEB id and status, one-space indent, no timestamp
// and a final newline, so repeating the export changes no byte. ``tests/fixtures/staff_links_decisions.json`` is the golden file both sides test against.
import type { AppliedDecision } from '../store/linkProposals'

export function linksFileText(decisions: AppliedDecision[]): string {
  const key = (d: AppliedDecision) => [d.source, d.external, d.feb, d.status]
  const sorted = [...decisions].sort((a, b) => {
    const [x, y] = [key(a), key(b)]
    for (let i = 0; i < x.length; i++) if (x[i] !== y[i]) return x[i] < y[i] ? -1 : 1
    return 0
  })
  const ordered = sorted.map(d => ({ source: d.source, external: d.external, feb: d.feb, status: d.status, reason: d.reason, by: d.by, ...(d.aliases?.length ? { aliases: [...new Set(d.aliases)].sort() } : {}) }))
  return `${JSON.stringify({ format: 1, decisions: ordered }, null, 1)}\n`
}
