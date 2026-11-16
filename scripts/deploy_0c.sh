#!/usr/bin/env bash
# scripts/deploy_0c.sh — Phase 0c: deploy the patched frontend (Next 16.4.6).
#
# The live frontend is served by forgerange-frontend.service straight from
# frontend/.next in this checkout, so building there IS the deploy. This
# script does it in an order that cannot leave the site down on a bad build:
#
#   1. Preflight. Nothing is stopped or changed. Fails if:
#        - the frontend tree differs from HEAD (deploy is from committed code),
#        - HEAD does not carry the patched versions,
#        - no env file defines NEXT_PUBLIC_API_BASE_URL, or any NEXT_PUBLIC_*
#          it defines is empty,
#        - the backend does not answer at that address.
#   2. Trial build of the committed tree in a throwaway directory (npm ci,
#      build), and a check that the bundle and the /uploads rewrite carry the
#      configured API address. Still nothing stopped.
#   3. Stop the service; set the current node_modules and .next aside.
#   4. npm ci, build in place; check the in-place bundle the same way.
#   5. Start the service; curl /login and /sessions/play.
#   Any failure after step 3 restores the previous build and restarts it.
#
# Usage (from anywhere):
#   sudo scripts/deploy_0c.sh             deploy
#        scripts/deploy_0c.sh --check     steps 1-2 only; no sudo needed
#   sudo scripts/deploy_0c.sh --rollback  put the previous build back
#
# After a good deploy the previous build stays in frontend/.next.pre0c and
# frontend/node_modules.pre0c (both git-ignored) until you delete them.

set -euo pipefail
umask 002

MODE="${1:-deploy}"
SERVICE="forgerange-frontend.service"
PORT=3000
WANT_NEXT="16.4.6"
VAR="NEXT_PUBLIC_API_BASE_URL"

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FE="$REPO/frontend"
OWNER="$(stat -c %U "$FE")"
BACKUP_SUFFIX="pre0c"
STAGE=""
STOPPED=0

say()  { printf '\n==> %s\n' "$*"; }
ok()   { printf '    ok: %s\n' "$*"; }
die()  { printf '\nFAILED: %s\n' "$*" >&2; exit 1; }

# npm and git always run as the checkout's owner, never as root, so no
# root-owned files appear in the repo.
as_owner() {
  if [ "$(id -u)" -eq 0 ]; then
    sudo -u "$OWNER" -H env "PATH=$PATH" "$@"
  else
    "$@"
  fi
}

# ---------------------------------------------------------------------------
# Env: the files Next reads for a production build, highest precedence first.
# ---------------------------------------------------------------------------
ENV_FILES=(.env.production.local .env.local .env.production .env)

env_value() {            # env_value <file> <VAR> -> value, quotes stripped
  sed -n -E "s/^[[:space:]]*(export[[:space:]]+)?$2=//p" "$1" | tail -1 \
    | sed -E "s/[[:space:]]+#.*$//; s/^[\"']//; s/[\"'][[:space:]]*$//; s/[[:space:]]+$//"
}

check_env() {
  local found=0 f name
  API_BASE=""
  for f in "${ENV_FILES[@]}"; do
    [ -f "$FE/$f" ] || continue
    found=1
    while IFS= read -r name; do
      [ -n "$(env_value "$FE/$f" "$name")" ] \
        || die "frontend/$f: $name is empty. Set it or remove the line."
    done < <(sed -n -E 's/^[[:space:]]*(export[[:space:]]+)?(NEXT_PUBLIC_[A-Z0-9_]+)=.*/\2/p' "$FE/$f" | sort -u)
    if [ -z "$API_BASE" ]; then
      API_BASE="$(env_value "$FE/$f" "$VAR")"
      [ -n "$API_BASE" ] && API_BASE_FILE="$f"
    fi
  done
  [ "$found" -eq 1 ] \
    || die "no env file in frontend/ (looked for: ${ENV_FILES[*]}). Copy frontend/.env.example to frontend/.env.local and fill it in."
  [ -n "$API_BASE" ] \
    || die "$VAR is not defined in any of: ${ENV_FILES[*]} (in frontend/)."
  [[ "$API_BASE" =~ ^https?://[^/[:space:]]+$ ]] \
    || die "$VAR='$API_BASE' must look like http(s)://host[:port] with no path or trailing slash."
  ok "$VAR=$API_BASE (frontend/$API_BASE_FILE); no empty NEXT_PUBLIC_* values"
}

# ---------------------------------------------------------------------------
# A build is right if the browser bundle and the rewrite carry API_BASE and
# nothing fell back to the localhost default.
# ---------------------------------------------------------------------------
check_bundle() {         # check_bundle <dir containing .next>
  local dir="$1" n
  [ -f "$dir/.next/BUILD_ID" ] || die "$dir/.next has no BUILD_ID; the build did not complete."
  n="$(grep -rlF -- "$API_BASE" "$dir/.next/static" | wc -l)"
  [ "$n" -gt 0 ] || die "built bundle in $dir does not contain $API_BASE."
  if [ "$API_BASE" != "http://localhost:8000" ] \
     && grep -rqF -- "http://localhost:8000" "$dir/.next/static"; then
    die "built bundle in $dir contains the localhost fallback; $VAR was not picked up by the build."
  fi
  grep -qF -- "$API_BASE/uploads/" "$dir/.next/routes-manifest.json" \
    || die "the /uploads rewrite in $dir does not point at $API_BASE."
  ok "bundle ($n files) and /uploads rewrite point at $API_BASE"
}

installed_next() {       # installed_next <dir containing node_modules>
  sed -n -E 's/^[[:space:]]*"version":[[:space:]]*"([^"]+)".*/\1/p' \
    "$1/node_modules/next/package.json" 2>/dev/null | head -1
}

http_code() { curl -s -o /dev/null -m 10 -w '%{http_code}' "$1" || true; }

wait_for_port() {
  local i
  for i in $(seq 1 30); do
    [ "$(http_code "http://127.0.0.1:$PORT/login")" != "000" ] && return 0
    sleep 1
  done
  return 1
}

# ---------------------------------------------------------------------------
# Rollback
# ---------------------------------------------------------------------------
restore_previous() {
  local d
  for d in .next node_modules; do
    [ -e "$FE/$d.$BACKUP_SUFFIX" ] || die "no frontend/$d.$BACKUP_SUFFIX to restore. Nothing was changed by this step."
  done
  systemctl stop "$SERVICE" || true
  for d in .next node_modules; do
    rm -rf "$FE/$d.failed"
    [ -e "$FE/$d" ] && mv "$FE/$d" "$FE/$d.failed"
    mv "$FE/$d.$BACKUP_SUFFIX" "$FE/$d"
  done
  systemctl start "$SERVICE"
  if wait_for_port && [ "$(http_code "http://127.0.0.1:$PORT/login")" = "200" ]; then
    ok "previous build restored and serving (/login 200), Next $(installed_next "$FE")"
  else
    die "previous build restored but /login is not answering. Check: journalctl -u $SERVICE -n 50"
  fi
  rm -rf "$FE/.next.failed" "$FE/node_modules.failed"
}

on_exit() {
  local code=$?
  [ -n "$STAGE" ] && rm -rf "$STAGE"
  if [ "$code" -ne 0 ] && [ "$STOPPED" -eq 1 ]; then
    STOPPED=0
    printf '\n!! Deploy failed after the service was stopped. Restoring the previous build.\n' >&2
    restore_previous || printf '!! Automatic restore failed. Run: sudo %s --rollback\n' "$0" >&2
  fi
  exit "$code"
}
trap on_exit EXIT

# ---------------------------------------------------------------------------
# Steps
# ---------------------------------------------------------------------------
preflight() {
  say "1. Preflight (nothing is stopped or changed)"

  for tool in git node npm curl sed grep; do
    command -v "$tool" >/dev/null || die "$tool not found in PATH."
  done

  [ -z "$(as_owner git -C "$REPO" status --porcelain -- frontend)" ] \
    || die "frontend/ has uncommitted or untracked changes. Deploy is from committed code: commit or remove them first.
$(as_owner git -C "$REPO" status --short -- frontend)"
  ok "frontend/ matches HEAD ($(as_owner git -C "$REPO" rev-parse --short HEAD))"

  grep -qE "\"next\":[[:space:]]*\"$WANT_NEXT\"" "$FE/package.json" \
    || die "frontend/package.json does not pin next $WANT_NEXT. Is the 0c commit on this branch?"
  grep -qF '"react-hooks/set-state-in-effect": "warn"' "$FE/eslint.config.mjs" \
    || die "frontend/eslint.config.mjs lacks the set-state-in-effect rule from the 0c commit."
  if grep -rqE '192\.168\.[0-9]+\.[0-9]+' "$FE/next.config.ts" "$FE/lib/api/client.ts"; then
    die "next.config.ts or lib/api/client.ts still hardcodes an address; the env-based API base commit is missing."
  fi
  ok "HEAD carries next $WANT_NEXT, the lint rule, and the env-based API base"

  check_env

  [ "$(http_code "$API_BASE/openapi.json")" = "200" ] \
    || die "backend does not answer at $API_BASE/openapi.json. A frontend built for that address would not work."
  ok "backend answers at $API_BASE"

  if [ "$MODE" = "deploy" ]; then
    systemctl cat "$SERVICE" >/dev/null 2>&1 || die "$SERVICE not found."
    for d in .next node_modules; do
      [ ! -e "$FE/$d.$BACKUP_SUFFIX" ] \
        || die "frontend/$d.$BACKUP_SUFFIX already exists from an earlier run. Delete it (if the current site is good) or run --rollback."
    done
    ok "$SERVICE exists; no leftover backups"
  fi
}

trial_build() {
  say "2. Trial build of HEAD in a throwaway directory (site still up)"
  STAGE="$(as_owner mktemp -d /var/tmp/forgerange-0c.XXXXXX)"
  as_owner sh -c "git -C '$REPO' archive HEAD frontend | tar -x -C '$STAGE'"
  for f in "${ENV_FILES[@]}"; do
    [ -f "$FE/$f" ] && as_owner cp "$FE/$f" "$STAGE/frontend/$f"
  done
  ( cd "$STAGE/frontend" && as_owner npm ci --no-audit --no-fund ) || die "npm ci failed in the trial copy."
  [ "$(installed_next "$STAGE/frontend")" = "$WANT_NEXT" ] \
    || die "trial install has next $(installed_next "$STAGE/frontend"), expected $WANT_NEXT."
  ( cd "$STAGE/frontend" && as_owner npm run build ) || die "build failed in the trial copy."
  check_bundle "$STAGE/frontend"
  rm -rf "$STAGE"; STAGE=""
}

deploy() {
  say "3. Stop $SERVICE and set the current build aside"
  systemctl stop "$SERVICE"
  STOPPED=1
  mv "$FE/.next" "$FE/.next.$BACKUP_SUFFIX"
  mv "$FE/node_modules" "$FE/node_modules.$BACKUP_SUFFIX"
  ok "previous build kept in frontend/.next.$BACKUP_SUFFIX and frontend/node_modules.$BACKUP_SUFFIX"

  say "4. npm ci and build in place"
  ( cd "$FE" && as_owner npm ci --no-audit --no-fund )
  [ "$(installed_next "$FE")" = "$WANT_NEXT" ] \
    || die "installed next is $(installed_next "$FE"), expected $WANT_NEXT."
  ( cd "$FE" && as_owner npm run build )
  check_bundle "$FE"

  say "5. Start $SERVICE and check it"
  systemctl start "$SERVICE"
  wait_for_port || die "nothing answered on :$PORT within 30 s. journalctl -u $SERVICE -n 50"
  local path code
  for path in /login /sessions/play; do
    code="$(http_code "http://127.0.0.1:$PORT$path")"
    [ "$code" = "200" ] || die "GET $path returned $code, expected 200."
    ok "GET $path -> 200"
  done
  systemctl is-active --quiet "$SERVICE" || die "$SERVICE is not active."
  STOPPED=0

  say "Deployed. Next $(installed_next "$FE"), build $(cat "$FE/.next/BUILD_ID")."
  cat <<EOF
    Check in a browser: log in, open an event, open /sessions/play.
    If something is wrong:   sudo $0 --rollback
    Once you are satisfied:  rm -rf "$FE/.next.$BACKUP_SUFFIX" "$FE/node_modules.$BACKUP_SUFFIX"
EOF
}

case "$MODE" in
  --check)
    preflight
    trial_build
    say "Check passed. Nothing was stopped or changed."
    ;;
  --rollback)
    [ "$(id -u)" -eq 0 ] || die "run with sudo."
    say "Rollback: restoring frontend/.next.$BACKUP_SUFFIX and frontend/node_modules.$BACKUP_SUFFIX"
    restore_previous
    echo "    package.json on disk still says $WANT_NEXT; the running site is the previous build."
    ;;
  deploy)
    [ "$(id -u)" -eq 0 ] || die "run with sudo (or use --check, which needs none)."
    preflight
    trial_build
    deploy
    ;;
  *)
    die "unknown option '$MODE'. Use no argument, --check, or --rollback."
    ;;
esac
