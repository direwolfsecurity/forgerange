#!/usr/bin/env bash
# ForgeRange Agentic Harness v1 – Combined check
#
# Runs every check even if one fails, then prints a summary and exits non-zero
# if any failed. (It used to stop at the first failure and hide the rest.)

set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

echo "🏗  Running ForgeRange checks from: $REPO_ROOT"

FAILED=()

run() {
  local name="$1"; shift
  echo; echo "▶ $name"
  if "$@"; then
    echo "✔ $name"
  else
    echo "✘ $name"
    FAILED+=("$name")
  fi
}

# Backend
run "backend endpoints"            python3 scripts/assert_backend.py

# Step 12 – Read-side immutability
run "read-side immutability"       python3 scripts/assert_step12_read.py

# Step 13B – Write-side immutability (reads live skills reference data)
run "skill write immutability"     python3 scripts/assert_step13b_skills.py

# Step 13B evaluator + Step 14 lifecycle transitions.
# These are pytest suites that build their own rows in a rolled-back
# transaction, so they need no seed data and write nothing to the live DB.
# (They replace assert_step13b_evaluator.py and assert_lifecycle_transitions.py.)
run "evaluator + lifecycle"        bash -c 'cd app && python -m pytest -q -W ignore tests/anchors/test_evaluator_harness.py tests/lifecycle'

# v2 Endpoint Freeze
#python3 scripts/assert_v2_endpoint_freeze.py

# Frontend
run "frontend"                     node scripts/assert_frontend.mjs

echo
if [ ${#FAILED[@]} -gt 0 ]; then
  echo "❌ ${#FAILED[@]} check(s) failed:"
  printf '   - %s\n' "${FAILED[@]}"
  exit 1
fi
echo "✅ All checks passed"
