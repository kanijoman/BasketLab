// The schema of the staff's database (#986). Idempotent (``IF NOT EXISTS``): every deploy may run it. Every table of the club carries ``club_id`` and the store filters by it on every query (invariant 3 of #895).
// A person belongs to ONE club (``memberships.person_id`` is the key). Times are seconds since the epoch (the tests move the clock).
export const SCHEMA = [
  `CREATE TABLE IF NOT EXISTS clubs (id text PRIMARY KEY, name text NOT NULL, created_sec bigint NOT NULL)`,
  `CREATE TABLE IF NOT EXISTS persons (id text PRIMARY KEY, sub text NOT NULL UNIQUE, email text NOT NULL, name text, project_admin boolean NOT NULL DEFAULT false, created_sec bigint NOT NULL)`,
  `CREATE TABLE IF NOT EXISTS memberships (person_id text PRIMARY KEY REFERENCES persons(id) ON DELETE CASCADE, club_id text NOT NULL REFERENCES clubs(id) ON DELETE CASCADE,
     role text NOT NULL CHECK (role IN ('lector','analista','admin')), created_sec bigint NOT NULL)`,
  `CREATE INDEX IF NOT EXISTS memberships_club ON memberships (club_id)`,
  `CREATE TABLE IF NOT EXISTS invitations (id text PRIMARY KEY, club_id text NOT NULL REFERENCES clubs(id) ON DELETE CASCADE, email text NOT NULL,
     role text NOT NULL CHECK (role IN ('lector','analista','admin')), created_sec bigint NOT NULL, used_sec bigint,
     used_by text REFERENCES persons(id) ON DELETE CASCADE)`,
  `CREATE INDEX IF NOT EXISTS invitations_email ON invitations (email)`,
]
