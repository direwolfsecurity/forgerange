# db/migrations

Plain, numbered SQL migrations. No Alembic, no framework.

## What lives here vs. schema.sql

- **`db/schema.sql`** is the *full current state* of the schema (a
  `pg_dump --schema-only` of the live DB). A **fresh install loads schema.sql
  directly** — it does not replay migrations from zero.
- **`db/migrations/NNN_*.sql`** exist to move an **already-deployed** database
  forward to that state, one reviewed change at a time. They are the ordered,
  replayable path for DBs that already hold data and cannot be dropped.

This directory is empty until the first real forward change is written; the live
schema is already current, so there is nothing to baseline.

## Rules

- One change per file, named `NNN_short_description.sql`
  (e.g. `001_add_anchor_weight.sql`). Zero-padded, strictly increasing.
- Never renumber or edit a file that has already been applied anywhere — write a
  new one instead.
- Files contain plain DDL/DML you could paste into `psql` yourself.
- Apply with `db/apply.sh` (tracks applied files in
  `forgerange.schema_migrations`, which it creates lazily on first run, and runs
  only new ones, one transaction each). `apply.sh` is a packaging-phase concern
  and may not exist yet.

## After any schema change

Re-dump `db/schema.sql` so its git diff is the human-readable history:

```
pg_dump "$POSTGRES_URL" --schema-only --no-owner --no-privileges \
  -n public -n purser -n forgerange > db/schema.sql
```

Then write the name of the newest migration that schema.sql now contains into
`db/BASELINE`. `db/fresh_install.sh` (used for brand-new databases, e.g. by
`deploy/classroom/install.sh`) loads schema.sql and marks every migration up to
BASELINE as applied, so a stale BASELINE would replay a migration twice.

Do **not** regenerate `app/models/` — those models are hand-written and
conform to the DB. `sqlacodegen` is a drift-checker only, never a source.
