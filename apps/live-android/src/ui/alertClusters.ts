/** The window of a cluster of alerts, in seconds of game clock from its first alert (#1262; decision of 4/12/2026). */
export const CLUSTER_WINDOW_S = 30

/**
 * Which cluster each alert belongs to (#1262): the alerts said within ``CLUSTER_WINDOW_S`` of game clock of the FIRST one of the cluster, in the same period, are one; measured from the first and
 * not chained (#1177: with ≈ 19 alerts in 10 minutes a chain swallows the whole game). The id of a cluster is the key of its first alert, so the same alerts give the same clusters. One clock per
 * match: ``reset`` when a new one starts.
 */
export class ClusterClock {
  private current: { id: string; start: number; period: number } | null = null

  /** The cluster of an alert said at ``elapsed`` seconds of game clock in ``period``; ``key`` (its key) names the cluster it starts. */
  of(elapsed: number, period: number, key: string): string {
    const c = this.current
    if (c && c.period === period && elapsed - c.start <= CLUSTER_WINDOW_S && elapsed >= c.start) return c.id
    this.current = { id: `racimo:${key}`, start: elapsed, period }
    return this.current.id
  }

  reset(): void {
    this.current = null
  }
}
