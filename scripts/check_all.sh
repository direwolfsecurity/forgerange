#!/usr/bin/env bash
# ForgeRange Agentic Harness v1 – Combined check

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

echo "🏗  Running ForgeRange checks from: $REPO_ROOT"

# Backend
python3 scripts/assert_backend.py

# Step 12 – Read-side immutability
python3 scripts/assert_step12_read.py

# Step 13B – Write-side immutability
python3 scripts/assert_step13b_skills.py

# Step 13B – Evaluator correctness
python3 scripts/assert_step13b_evaluator.py

# Step 14 – Lifecycle transitions (authoritative state machine)
python3 scripts/assert_lifecycle_transitions.py

# v2 Endpoint Freeze
#python3 scripts/assert_v2_endpoint_freeze.py

# Frontend
node scripts/assert_frontend.mjs

echo ""
echo "✅ All checks passed."
