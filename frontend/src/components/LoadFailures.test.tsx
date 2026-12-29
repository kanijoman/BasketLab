import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ScopedAccessError } from '@live-package/crypto'
import LoadFailures from './LoadFailures'
import NoData from './ui/NoData'
import { DataNotAvailable, DataUnavailable } from '@/datasource/resolve'

// Issue #1432: without a connection sixteen of the nineteen pages of Analytics said there was no data, or nothing at all. The shell says it for all of them, from the reads the page is waiting for.
const DOWN = new DataUnavailable('No se pudo conectar con los datos publicados.')
const NOTICE = 'No se han podido cargar todos los datos de esta página.'

let client: QueryClient
/** A page that reads one thing, and says there is none when it has nothing to show. */
function Page({ name, read, enabled = true }: { name: string; read: () => Promise<string[]>; enabled?: boolean }) {
  const { data = [], isLoading } = useQuery({ queryKey: [name], queryFn: read, enabled })
  if (isLoading) return <p>Cargando {name}</p>
  return data.length ? <p>{data.join()}</p> : <NoData><p>No hay {name}</p></NoData>
}
const show = (children: React.ReactNode) => {
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}><LoadFailures>{children}</LoadFailures></QueryClientProvider>)
}
afterEach(cleanup)

describe('the notice of what could not be read', () => {
  it('says it above the page, with the reason, and the page does not say there is no data', async () => {
    show(<Page name="tiros" read={() => Promise.reject(DOWN)} />)
    const notice = await screen.findByRole('alert')
    expect(notice).toHaveTextContent(NOTICE)
    expect(notice).toHaveTextContent(DOWN.message)
    expect(screen.queryByText('No hay tiros')).toBeNull()
  })

  it('leaves what did load where it is', async () => {
    show(<><Page name="tiros" read={() => Promise.reject(DOWN)} /><Page name="equipos" read={async () => ['ALFA']} /></>)
    await screen.findByRole('alert')
    expect(screen.getByText('ALFA')).toBeInTheDocument()
  })

  it('does not read out an error that is not written for the reader', async () => {
    show(<Page name="tiros" read={() => Promise.reject(new TypeError("Cannot read properties of undefined (reading 'x')"))} />)
    expect((await screen.findByRole('alert')).textContent).not.toMatch(/undefined/)
  })

  it.each([
    ['nothing of it is published: the page says there is none', new DataNotAvailable('shots'), 'No hay tiros'],
    ['the reader has no key: the page asks for the invitation', new ScopedAccessError('sin acceso'), 'No hay tiros'],
  ])('is not there when %s', async (_name, error, says) => {
    show(<Page name="tiros" read={() => Promise.reject(error)} />)
    expect(await screen.findByText(says)).toBeInTheDocument()
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('is not there for a read of a page that is no longer on the screen', async () => {
    const view = show(<Page name="tiros" read={() => Promise.reject(DOWN)} />)
    await screen.findByRole('alert')
    view.rerender(<QueryClientProvider client={client}><LoadFailures><Page name="equipos" read={async () => []} /></LoadFailures></QueryClientProvider>)
    expect(await screen.findByText('No hay equipos')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('is not there when what fails is a refresh: the page keeps showing what it had', async () => {
    const read = vi.fn().mockResolvedValueOnce(['ALFA']).mockRejectedValue(DOWN)
    show(<Page name="equipos" read={read} />)
    await screen.findByText('ALFA')
    await act(() => client.refetchQueries())
    expect(client.getQueryState(['equipos'])?.status).toBe('error')
    expect(screen.queryByRole('alert')).toBeNull()
    expect(screen.getByText('ALFA')).toBeInTheDocument()
  })
})

describe('«Reintentar»', () => {
  it('asks again only for what failed, and the notice goes when it comes', async () => {
    const shots = vi.fn().mockRejectedValueOnce(DOWN).mockResolvedValue(['un tiro'])
    const teams = vi.fn().mockResolvedValue(['ALFA'])
    show(<><Page name="tiros" read={shots} /><Page name="equipos" read={teams} /></>)
    fireEvent.click(await screen.findByRole('button', { name: 'Reintentar' }))
    expect(await screen.findByText('un tiro')).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByRole('alert')).toBeNull())
    expect(teams).toHaveBeenCalledTimes(1)
  })

  it('stays, busy, while it asks (whoever pressed it does not lose the place), and says it again if it fails again', async () => {
    let fail: (error: Error) => void = () => undefined
    const read = vi.fn().mockRejectedValueOnce(DOWN).mockImplementationOnce(() => new Promise((_, reject) => { fail = reject }))
    show(<Page name="tiros" read={read} />)
    fireEvent.click(await screen.findByRole('button', { name: 'Reintentar' }))
    await screen.findByText('Cargando tiros')
    expect(screen.getByRole('button', { name: /Reintentar/ })).toBeDisabled()
    expect(screen.getByRole('alert')).toHaveTextContent(DOWN.message)
    act(() => fail(new DataUnavailable('Los datos publicados no responden (HTTP 503).')))
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('HTTP 503'))
    expect(screen.getByRole('button', { name: 'Reintentar' })).toBeEnabled()
  })
})

it('outside the shell, a page that has nothing to show says so', () => {
  render(<NoData><p>No hay tiros</p></NoData>)
  expect(screen.getByText('No hay tiros')).toBeInTheDocument()
})
