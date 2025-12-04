#!/usr/bin/env bash
# ForgeRange Agentic Harness v1 – Combined check

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

echo "🏗  Running ForgeRange checks from: $REPO_ROOT"

# Backend (run inside backend venv if you use one)
python3 scripts/assert_backend.py

# Frontend
node scripts/assert_frontend.mjs

echo ""
echo "✅ All checks passed."
