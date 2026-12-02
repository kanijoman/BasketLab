// A keyed cache of what is read from the publication (#1165): one read per key, shared by whoever asks while it is pending, and never remembering that something is not published (`null`) or that a
// read failed (it may be published, or the reader may have the key, the next time). `clearMemos` forgets every cache (tests, or after a new export).
export interface Memo<T> {
  get(key: string, load: () => Promise<T | null>): Promise<T | null>
  clear(): void
}

const all: Memo<never>[] = []

export function memo<T>(): Memo<T> {
  const reads = new Map<string, Promise<T | null>>()
  const cache: Memo<T> = {
    get(key, load) {
      let pending = reads.get(key)
      if (!pending) {
        pending = load()
        reads.set(key, pending)
        pending.then(data => { if (data === null) reads.delete(key) }, () => reads.delete(key))
      }
      return pending
    },
    clear: () => reads.clear(),
  }
  all.push(cache as Memo<never>)
  return cache
}

export const clearMemos = (): void => all.forEach(cache => cache.clear())
