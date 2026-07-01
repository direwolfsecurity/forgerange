# db/ — database-first schema management

The live PostgreSQL DB on `192.168.100.200` is authoritative. This directory is
how that schema is versioned in git. No Alembic, no ORM-authored schema.

## Contents

- **`schema.sql`** — the full current schema (`pg_dump --schema-only` of the
  live DB, `--no-owner --no-privileges`). This is the committed **source of
  truth**; a fresh install loads it directly. Re-dump and commit it after any
  schema change so its git diff is the human-readable history:
  ```
  pg_dump "$POSTGRES_URL" --schema-only --no-owner --no-privileges \
    -n public -n purser -n forgerange > db/schema.sql
  ```
- **`migrations/`** — plain, numbered SQL migrations (`NNN_*.sql`) that move an
  *already-deployed* DB forward to match `schema.sql`. See
  [`migrations/README.md`](./migrations/README.md) for the rules and workflow.

## Non-negotiables

- The app does **not** author schema. There is no `create_all()` on startup.
- Alembic is **not** used and must not be reintroduced.
- `app/models/` is **hand-written** and conforms to the DB. Do NOT auto-generate
  or overwrite it. `sqlacodegen` is a drift-checker only, never a source.
- Never run DDL/DML against the live DB ad-hoc. The Postgres MCP connection
  (`forgerange-db`) is read-only by design; schema writes go through the owner
  role via `MIGRATION_DATABASE_URL` and `db/apply.sh`.
