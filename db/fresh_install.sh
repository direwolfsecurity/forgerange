#!/usr/bin/env bash
# db/fresh_install.sh — create the ForgeRange schema in a NEW, EMPTY database.
#
#   1. db/fresh/000_external_schemas.sql  (empty stand-ins schema.sql points at)
#   2. db/schema.sql                      (the full schema, as last dumped)
#   3. marks every migration up to db/BASELINE as applied, because schema.sql
#      already contains them
#   4. db/apply.sh                        (migrations newer than the dump)
#
# It refuses to touch a database that already has a forgerange schema: use
# db/apply.sh for those.
#
# Uses MIGRATION_DATABASE_URL (owner role).
#   set -a; source .env; set +a; ./db/fresh_install.sh
#
# Keep db/BASELINE in step with schema.sql: after re-dumping schema.sql, write
# the name of the newest migration it includes into db/BASELINE.

set -euo pipefail

: "${MIGRATION_DATABASE_URL:?MIGRATION_DATABASE_URL must be set (source .env first)}"

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BASELINE="$(tr -d '[:space:]' < "$DIR/BASELINE")"

if [ ! -f "$DIR/migrations/$BASELINE" ]; then
  echo "db/BASELINE names $BASELINE, which is not in db/migrations/." >&2
  exit 1
fi

exists=$(psql "$MIGRATION_DATABASE_URL" -tAc \
  "SELECT 1 FROM information_schema.schemata WHERE schema_name = 'forgerange'")
if [ "$exists" = "1" ]; then
  echo "This database already has a forgerange schema. Use db/apply.sh instead." >&2
  exit 1
fi

# A new database comes with an empty "public" schema; schema.sql creates its
# own. Drop it only if it really is empty.
in_public=$(psql "$MIGRATION_DATABASE_URL" -tAc \
  "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public'")
if [ "$in_public" != "0" ]; then
  echo "The public schema is not empty. This is not a new database; stopping." >&2
  exit 1
fi
psql "$MIGRATION_DATABASE_URL" -v ON_ERROR_STOP=1 -q -c "DROP SCHEMA IF EXISTS public;"

echo "loading: fresh/000_external_schemas.sql"
psql "$MIGRATION_DATABASE_URL" -v ON_ERROR_STOP=1 -q -1 -f "$DIR/fresh/000_external_schemas.sql"

echo "loading: schema.sql"
psql "$MIGRATION_DATABASE_URL" -v ON_ERROR_STOP=1 -q -1 -f "$DIR/schema.sql"

# schema.sql resets search_path for its own session only; nothing to undo.

echo "marking migrations up to $BASELINE as applied (they are in schema.sql)"
psql "$MIGRATION_DATABASE_URL" -v ON_ERROR_STOP=1 -q -c "
  CREATE TABLE IF NOT EXISTS forgerange.schema_migrations (
    filename text PRIMARY KEY,
    applied_at timestamptz NOT NULL DEFAULT now()
  );"
for f in "$DIR"/migrations/*.sql; do
  name="$(basename "$f")"
  if [[ "$name" > "$BASELINE" ]]; then
    break
  fi
  psql "$MIGRATION_DATABASE_URL" -v ON_ERROR_STOP=1 -q -c \
    "INSERT INTO forgerange.schema_migrations (filename) VALUES ('$name') ON CONFLICT DO NOTHING;"
done

"$DIR/apply.sh"
echo "fresh install done"
