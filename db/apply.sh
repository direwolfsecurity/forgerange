#!/usr/bin/env bash
# db/apply.sh — apply pending db/migrations/*.sql to an already-deployed DB.
#
# Uses MIGRATION_DATABASE_URL (owner role), never the read-only MCP connection.
# Tracks applied files by name in forgerange.schema_migrations (created lazily
# on first run) and applies each not-yet-applied file in its own transaction.
#
# Usage:
#   source .env && ./db/apply.sh

set -euo pipefail

: "${MIGRATION_DATABASE_URL:?MIGRATION_DATABASE_URL must be set (source .env first)}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MIGRATIONS_DIR="$SCRIPT_DIR/migrations"

psql "$MIGRATION_DATABASE_URL" -v ON_ERROR_STOP=1 -q -c "
  CREATE TABLE IF NOT EXISTS forgerange.schema_migrations (
    filename text PRIMARY KEY,
    applied_at timestamptz NOT NULL DEFAULT now()
  );
"

shopt -s nullglob
for f in "$MIGRATIONS_DIR"/*.sql; do
  name="$(basename "$f")"

  already=$(psql "$MIGRATION_DATABASE_URL" -tAc \
    "SELECT 1 FROM forgerange.schema_migrations WHERE filename = '$name'")

  if [ "$already" = "1" ]; then
    echo "skip (already applied): $name"
    continue
  fi

  echo "applying: $name"
  psql "$MIGRATION_DATABASE_URL" -v ON_ERROR_STOP=1 -1 -f "$f"
  psql "$MIGRATION_DATABASE_URL" -v ON_ERROR_STOP=1 -q -c \
    "INSERT INTO forgerange.schema_migrations (filename) VALUES ('$name');"
  echo "applied: $name"
done
