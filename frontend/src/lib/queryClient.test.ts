import { afterEach, describe, expect, it, vi } from 'vitest'
import { onlineManager, QueryObserver } from '@tanstack/react-query'
import { DataNotAvailable, DataUnavailable } from '@/datasource/resolve'
import { createQueryClient } from './queryClient'

// What the pages of the two webs do with a read that fails (issue #1432).
const DOWN = new DataUnavailable('No se pudo conectar con los datos publicados.')
afterEach(() => { onlineManager.setOnline(true); vi.useRealTimers() })

describe('the cache of what the pages read', () => {
  it.each([
    ['a failure is tried once more', DOWN, 2],
    ['what is not published is not: asking again would not bring it', new DataNotAvailable('shots'), 1],
  ])('%s', async (_name, error, times) => {
    vi.useFakeTimers()
    const read = vi.fn().mockRejectedValue(error)
    const answer = createQueryClient().ensureQueryData({ queryKey: ['x'], queryFn: read }).catch(e => e)
    await vi.runAllTimersAsync()
    expect(await answer).toBe(error)
    expect(read).toHaveBeenCalledTimes(times)
  })

  it('without a connection a read is not left waiting in silence, with the page as if there was nothing: it is tried (the browser may keep the file) and, if it fails, it is a failure', async () => {
    onlineManager.setOnline(false)
    const client = createQueryClient()
    expect(await client.fetchQuery({ queryKey: ['kept'], queryFn: async () => 'from the browser' })).toBe('from the browser')
    await expect(client.fetchQuery({ queryKey: ['gone'], queryFn: async () => { throw DOWN }, retry: false })).rejects.toBe(DOWN)
  })

  it('what failed is asked again by itself when the connection comes back', async () => {
    onlineManager.setOnline(false)
    const client = createQueryClient()
    client.mount()
    const read = vi.fn().mockRejectedValueOnce(DOWN).mockResolvedValue('data')
    const page = new QueryObserver(client, { queryKey: ['x'], queryFn: read, retry: false })
    const leave = page.subscribe(() => undefined)
    await vi.waitFor(() => expect(page.getCurrentResult().isError).toBe(true))
    onlineManager.setOnline(true)
    await vi.waitFor(() => expect(page.getCurrentResult().data).toBe('data'))
    leave()
    client.unmount()
  })
})
