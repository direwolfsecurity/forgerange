# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What ForgeRange is

A cyber-range management and analytics platform. It authors "experiences" (training scenarios), provisions them onto Proxmox VMs, captures learner behavior as xAPI telemetry, and scores it against pedagogical frameworks (MITRE ATT&CK, Dreyfus, Bloom). Three deployed nodes: DB (`192.168.100.200`, PostgreSQL 16), Analytics (`192.168.100.201`, Yet Analytics SQL LRS + Grafana), Range Manager (`192.168.100.202`, FastAPI + Next.js). Note: the top-level `README.md` is a Phase-1 scaffold and is out of date (it references a `backend/` dir and port 8000/8080 inconsistently); trust the layout below.

## Layout

- `app/` — FastAPI backend. This directory **is** the Python import root (flat package, not `app/app`). Imports inside tests use `authoring.policy`, `validation.engine`, etc. — NOT `app.foo` — but application code and scripts import as `app.foo` from the repo root. See "Running things" for why both exist.
- `runtime/` — the provisioning/orchestration stack (Proxmox cloning, network bridges, Zeek sensor bring-up, traffic mirroring, session allocation). Standalone Python, invoked by scripts and by `app/routes/provision.py`.
- `frontend/` — Next.js 16 (App Router, React 19, Tailwind v4, shadcn/ui). The active frontend. `frontend_old/` is dead.
- `config/` — JSON descriptors for infra (targets, sensors, networks, participants), experiences, anchors, evidence schemas. Loaded by `runtime/config_loader.py`.
- `docs/` — the authoritative design specs. `forge_range_authoring_contract.md` (lifecycle law), `ForgeRange_v2_API_spec.md`, `capability_resolution_policy_adapter_reference_forge_range.md` are the ones worth reading before non-trivial work.
- `scripts/` — the assertion harness (see below).
- `db/`, `migrations/` — schema management (see "Database" — there are two competing mechanisms).

## Running things

Backend (from repo root, venv already exists):
```bash
./run.sh                     # uvicorn app.main:app on 127.0.0.1:8000
source venv/bin/activate     # if running commands manually
```

Frontend:
```bash
cd frontend && npm run dev   # :3000
```

Full check harness (run before considering backend+frontend work done):
```bash
bash scripts/check_all.sh
```
This runs `scripts/assert_*.py` (backend import + endpoint presence, read-side immutability, skill-write immutability, evaluator correctness, lifecycle transitions) then `scripts/assert_frontend.mjs`. These asserts are the project's governance gate — treat a failure as a real regression, not a flaky check.

Tests (pytest config lives in `app/pytest.ini` with `pythonpath = .`, so run from `app/`):
```bash
cd app && python -m pytest                              # all
cd app && python -m pytest tests/validation             # one suite
cd app && python -m pytest tests/authoring/test_frameworks_facet_write.py::test_name
```
Test import conventions are strict and documented in `docs/pytest_namespace_import_conventions_forge_range.md`: `conftest.py` holds fixtures ONLY, helpers go in `helpers.py` and are imported explicitly, test dirs using relative imports need `__init__.py`, never touch `sys.path`. Copy an existing green suite when adding one.

Frontend checks: `npm run check:frontend` (= `lint` + `type-check`).

## Architecture — the parts that span files

### Experience lifecycle is a contract enforced by code, not a status field

An experience moves `draft → measurable → publishable → operational → archived`. This is the core domain concept. Three files implement it and they must stay consistent with `docs/forge_range_authoring_contract.md`:

- `app/validation/engine.py` — `validate_experience(authoring_state)` is a **pure, no-I/O, non-mutating** function that inspects facets (frameworks, dimensions, anchors, sensors, constraints, targets, reset_policy) and returns `blocking`/`warnings` lists plus `can_enter` gates. Each facet blocks exactly one gate: measurability blockers = frameworks/dimensions/anchors/sensors; publishability = targets (and **any warning** blocks publishable); operational = reset_policy.
- `app/core/lifecycle.py` — enforces that transitions are single-step adjacent moves along the ordered states.
- `app/authoring/policy.py` — `compute_authoring_policy(experience, validation, actor)` turns validation truth + the actor's capabilities into a UI-drivable policy map (which transitions are allowed and why, per-facet editor mode, save-enabled). Operational experiences are locked for editing. The frontend renders directly from this map (`frontend/lib/authoring/`), so backend and frontend affordances never diverge.

The contract's change policy is real: **modify/add a golden pytest case first, watch it fail, then change the engine.** Do not make silent semantic changes to lifecycle rules.

### Capabilities, not role checks

Authorization is capability-based. `app/core/capabilities.py` is the ONLY place roles are enumerated (`ROLE_CAPABILITIES`), and `resolve_capabilities(...)` is a pure function that maps a user + scope (org/event/team) to a capability set, pruning powers when scope context is absent. `super_admin` gets `"*"`. `app/core/policies.py` provides `assert_has_capability(...)` and named `assert_can_*` helpers that raise 403 — routes call these rather than checking `user.role` directly. `app/core/security.py` still has older role-based helpers (`get_current_admin`, `require_roles`, `scoped_query`); prefer the capability path for new code. The frontend mirrors this in `frontend/lib/capabilities/`.

### Runtime provisioning is layered and repository-backed

`runtime/` separates planning from execution: `session_allocator.py` (pick node/IPs/bridge) → `deployment_plan.py` → `session_provisioner.py` (orchestrates `proxmox_client.py` clone, `zeek_provisioner.py` sensor, `traffic_mirror.py` port mirroring). DB access goes through `runtime/repositories/*` and `runtime/uow.py` (unit of work), kept separate from the `app/` SQLAlchemy models. VMs progress through explicit allocation states (planned → cloning → configured → starting → running / error). Provisioning is driven by JSON in `config/` via `config_loader.py`.

### Models

SQLAlchemy 2.0, all tables under `schema="forgerange"`, UUID PKs. Every model must be imported in `app/models/__init__.py` (order matters — Target before Event, etc.) so relationships resolve on the shared `Base` registry. Models are one-file-per-entity under `app/models/` (hand-written, conform to the DB — see the Database section). Secrets (Proxmox passwords) are Fernet-encrypted via helpers in `security.py`; `FORGERANGE_FERNET_KEY` must be set or the app refuses to boot.

### Frontend API access

All backend calls go through `frontend/lib/api/client.ts` (`apiFetch` + `get/post/put/del`), which uses `credentials: "include"` — auth is an HttpOnly `session` cookie carrying the JWT. Base URL comes from `NEXT_PUBLIC_API_BASE_URL`; never hardcode it in components. Per-domain typed wrappers live alongside in `frontend/lib/api/`.

## Database — database-first, single source of truth

- The live PostgreSQL DB on 192.168.100.200 is authoritative. `db/schema.sql`
  (pg_dump --schema-only) is the committed source of truth; re-dump it after any
  schema change and commit.
- The app does NOT author schema. There is no create_all() on startup.
- Alembic is NOT used and must not be reintroduced. Schema changes are plain
  numbered SQL in `db/migrations/`, applied to existing DBs with `db/apply.sh`.
- `app/models/` is hand-written and conforms to the DB. Do NOT auto-generate or
  overwrite it. sqlacodegen is a drift-checker only, never a source.
- Never run DDL/DML against the live DB from the app or ad-hoc. The Postgres MCP
  connection (`forgerange-db`) is read-only by design.

The app reads `POSTGRES_URL` from `.env`; schema writes use the owner role via
`MIGRATION_DATABASE_URL`.

## Conventions

- New CRUD module = migration/model + Pydantic schemas (`<Entity>Base/Create/Update/Out`, `from_attributes = True`) + `app/routes/<entity>.py` + `include_router` in `app/main.py`. `app/README.md` §4 has the full checklist and matches current practice for the CRUD parts.
- `main.py` router wiring is verbose and partly commented-out — when adding a route, add both the import and the `include_router` call, and verify with `scripts/assert_backend.py` which checks endpoint presence against the API spec.
- Read-only projections live under `app/routes/read/` and `app/schemas/read/`; they are deliberately immutable and covered by `assert_step12_read.py`.
