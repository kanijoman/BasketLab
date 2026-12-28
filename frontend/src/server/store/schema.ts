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
  // Proposals of identity links (#980, #898): an analyst proposes, the administrator of the project applies, or decides with no proposal and then there is no club (#1400). The people are SET NULL on delete: a
  // removed person leaves the proposal anonymous (RGPD).
  `CREATE TABLE IF NOT EXISTS link_proposals (id text PRIMARY KEY, club_id text REFERENCES clubs(id) ON DELETE CASCADE, source text NOT NULL, external text NOT NULL, feb text NOT NULL,
     status text NOT NULL CHECK (status IN ('linked','rejected')), reason text NOT NULL, proposed_by text REFERENCES persons(id) ON DELETE SET NULL, created_sec bigint NOT NULL,
     state text NOT NULL DEFAULT 'pending' CHECK (state IN ('pending','applied','dismissed')), resolved_by text REFERENCES persons(id) ON DELETE SET NULL, resolved_sec bigint)`,
  `ALTER TABLE link_proposals ADD COLUMN IF NOT EXISTS aliases jsonb`,                      // #1370: the other FEB ids the person of the proposal had (null = none; the column came later)
  `ALTER TABLE link_proposals ALTER COLUMN club_id DROP NOT NULL`,                          // #1400: the tables made before it; on the others it changes nothing
  `CREATE UNIQUE INDEX IF NOT EXISTS link_proposals_pending ON link_proposals (club_id, source, external, feb, status) WHERE state = 'pending'`,
  // Rate limit (#1363): hits per bucket (route and a hash of the client) and fixed window; old windows are deleted as new ones start. Not part of the cold backup (it is not data of the staff).
  `CREATE TABLE IF NOT EXISTS rate_limits (bucket text NOT NULL, window_start bigint NOT NULL, hits integer NOT NULL, PRIMARY KEY (bucket, window_start))`,
  `CREATE INDEX IF NOT EXISTS rate_limits_window ON rate_limits (window_start)`,
  // What the pipeline would refuse in links.json cannot exist even if two moderations commit at once (the check of ``resolve`` reads only what is committed): one decision per pair, which two ids of FEB have in no
  // order (#1413), and one staff link per player of another source: an id of FEB may be one person with several. The rule of the links counted FEB until then, so its index has another name and the old one goes: with the
  // same name, a database that had it would keep it, or make it again on every start.
  `CREATE UNIQUE INDEX IF NOT EXISTS link_proposals_applied_pair ON link_proposals (source, external, feb) WHERE state = 'applied'`,
  `CREATE UNIQUE INDEX IF NOT EXISTS link_proposals_applied_ids ON link_proposals (LEAST(external, feb), GREATEST(external, feb)) WHERE state = 'applied' AND source = 'feb'`,
  `CREATE UNIQUE INDEX IF NOT EXISTS link_proposals_applied_player ON link_proposals (source, external) WHERE state = 'applied' AND status = 'linked' AND source <> 'feb'`,
  `DROP INDEX IF EXISTS link_proposals_applied_link`,
]
