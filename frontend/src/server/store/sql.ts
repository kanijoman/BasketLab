// The only thing the store asks of a database (#986): parameterised queries ($1, $2…) and a transaction. Neon's pool implements it in production (#987) and PGlite in the tests.
export interface Sql {
  query<T = Record<string, unknown>>(text: string, params?: unknown[]): Promise<{ rows: T[] }>
  transaction<T>(fn: (tx: Sql) => Promise<T>): Promise<T>
}
