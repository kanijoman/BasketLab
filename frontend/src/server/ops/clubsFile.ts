// ``decisions/clubs.json`` (#1375): who the publication of Talent is sealed for (``src/market/access.py`` reads it). The ids of the clubs alone, no name and no person: the archive does not need to know who they
// are. Sorted, one-space indent and no timestamp, as ``linksFile``: repeating the export changes no byte. ``tests/fixtures/staff_clubs.json`` is the golden file both sides test against.
export const clubsFileText = (ids: string[]): string => `${JSON.stringify({ format: 1, clubs: [...ids].sort() }, null, 1)}\n`
