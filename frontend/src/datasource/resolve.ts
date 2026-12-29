// The ONE policy of the published files (issues #329, #334, #1199): a dataset reads them and NOTHING asks a server in its place. Two things can go wrong and they are not the same (#1432):
//   · the files were read and do not have it (`null`, or an error that is `notPublished`): the page says there is none, or gets the neutral value of the caller («nothing published» is an empty list);
//   · they could not be read (no connection, a host that does not answer, a damaged file): it is a failure and always reaches the page, which would otherwise say there is no data. `LoadFailures` tells it.
// An access problem (`ScopedAccessError`) is neither: the reader must unlock.
import type { Dataset } from './switch'

/** The published data cannot answer this. The message is for the reader. */
export class DataUnavailable extends Error {
  /** It is known that the publication does not have it, so asking again does not help; otherwise it could not be read (down, unknown version, damaged). */
  readonly notPublished: boolean = false
}

/** The published files do not have the answer to this question. */
export class DataNotAvailable extends DataUnavailable {
  override readonly notPublished = true
  constructor(readonly dataset: Dataset) {
    super('Estos datos no están disponibles todavía para esta competición. Prueba con otra competición o vuelve más tarde.')
  }
}

/** The files were read and do not have it. */
export const isNotPublished = (error: unknown): boolean => error instanceof DataUnavailable && error.notPublished

/** The files could not be read: whoever goes on without them has to say so. */
export const isUnread = (error: unknown): boolean => error instanceof DataUnavailable && !error.notPublished

export async function fromSource<T>(dataset: Dataset, local: () => Promise<T | null>, whenNotPublished?: () => T): Promise<T> {
  try {
    const answer = await local()
    if (answer !== null) return answer
  } catch (error) {
    if (!whenNotPublished || !isNotPublished(error)) throw error
  }
  if (whenNotPublished) return whenNotPublished()
  throw new DataNotAvailable(dataset)
}
