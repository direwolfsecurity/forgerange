# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What ForgeRange is

A cyber-range management and analytics platform. It authors "experiences" (training scenarios), provisions them onto Proxmox VMs, captures learner behavior as xAPI telemetry, and scores it against pedagogical frameworks (MITRE ATT&CK, Dreyfus, Bloom). Three deployed nodes: DB (`192.168.100.200`, PostgreSQL 16), Analytics (`192.168.100.201`, Yet Analytics SQL LRS + Grafana), Range Manager (`192.168.100.202`, FastAPI + Next.js), plus the Proxmox node (`192.168.100.71`). The backend is **FastAPI** (not Flask); the live route table (`app.main:app`) is the truth for what endpoints exist. The top-level `README.md` is a short pointer to this file and `docs/`.

Where the project stands is recorded in the living record at the bottom of `docs/cleanup_and_db_adoption_brief.md` — read its latest STATUS section first. The current frontend audit and restart recommendation is `docs/frontend_audit_2026-11.md`.

## Layout

- `app/` — FastAPI backend. This directory **is** the Python import root (flat package, not `app/app`). Imports inside tests use `authoring.policy`, `validation.engine`, etc. — NOT `app.foo` — but application code and scripts import as `app.foo` from the repo root. See "Running things" for why both exist.
- `runtime/` — the provisioning/orchestration stack (Proxmox cloning, network bridges, Zeek sensor bring-up, traffic mirroring, session allocation, the session queue worker, reconciler, teardown, completion) and `runtime/evidence/` (evidence engine). Standalone Python, invoked by scripts and by `app/routes/provision.py` / `app/routes/sessions.py`. Tests in `runtime/tests/` (run from the repo root: `python -m pytest runtime/tests`).
- `frontend/` — Next.js 16 (App Router, React 19, Tailwind v4, shadcn/ui). The only frontend. A structural restart is planned — see `docs/frontend_audit_2026-11.md` before doing frontend work.
- `config/` — JSON descriptors for infra (targets, sensors, networks, participants), experiences, anchors, evidence schemas. Loaded by `runtime/config_loader.py`.
- `docs/` — the authoritative design specs. `forge_range_authoring_contract.md` (lifecycle law), `ForgeRange_v2_API_spec.md`, `capability_resolution_policy_adapter_reference_forge_range.md` are the ones worth reading before non-trivial work.
- `scripts/` — the assertion harness (see below).
- `db/` — schema management: `db/schema.sql`, numbered SQL in `db/migrations/`, `db/apply.sh` (see "Database").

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

### This checkout is also production

Two systemd units serve directly from `/opt/forgerange`:

- `forgerange.service` — `uvicorn app.main:app --host 0.0.0.0 --port 8000` as user `forgerange`. It already holds port 8000; do not kill it. Run QA instances on another port.
- `forgerange-frontend.service` — `npm run start` (`next start`, :3000) as `www-data`, serving `frontend/.next`.

Consequences:

- **`npm run build` inside `frontend/` is a deploy.** It overwrites the directory the live server reads. To check a build, build in an isolated copy outside the repo. Only build in place as an approved deploy, followed by a restart of `forgerange-frontend.service`.
- Backend code changes go live on the next restart of `forgerange.service`, committed or not.
- Restarting either unit needs sudo and the user's approval.
- The session queue worker (`python -m runtime.session_worker`) and node reconciler (`runtime/reconcile_node.py`) have no systemd unit; nothing processes queued sessions unless one is started by hand.

Separating the dev checkout from the served release is planned (Phase 0d) but not done.

### Classroom install (one server)

`deploy/classroom/install.sh` puts Postgres, the backend, the built frontend and nginx (the only door, 80/443) on one Ubuntu 24.04 box at `/opt/forgerange`, no Docker, analytics off. Dry run unless `--go`. Pages and API are one site (`NEXT_PUBLIC_API_BASE_URL` empty), so the cookie needs no CORS; `FORGERANGE_COOKIE_SECURE=true` under HTTPS. `--single-org NAME` sets `FORGERANGE_ORG_MODE=single` + `FORGERANGE_ORG_ID` (a classroom); the default is multi-org. New databases are created by `db/fresh_install.sh` (schema.sql + `db/BASELINE`); keep `db/BASELINE` in step whenever schema.sql is re-dumped. First login: `scripts/create_user.py`. Guide: `deploy/classroom/README.md`.

Players are aliases only. `POST /api/users/roster` makes logins with a one-time setup code and sets `users.must_change_password`; while it is set, `get_current_user` refuses everything except `FIRST_LOGIN_ALLOWED` (me, capabilities, password, logout), and the frontend `(authed)/layout.tsx` shows only the password form. Range devices go to teams through `team_assets` (one team per device); `GET /api/range/teams.csv` is rangeplay's `/etc/direwolf-ansible/teams.csv` (range repo, `assets/white/ansible/`), so keep its format (`team,seat`, normalized team names) in step with `inventory.py`'s `read_teams`.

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

Authorization is capability-based. `app/core/capabilities.py` is the ONLY place roles are enumerated (`ROLE_CAPABILITIES`), and `resolve_capabilities(...)` is a pure function that maps a user + scope (org/event/team) to a capability set, pruning powers when scope context is absent. `super_admin` gets `"*"`. `app/core/policies.py` provides `assert_has_capability(...)` and named `assert_can_*` helpers that raise 403 — routes call these rather than checking `user.role` directly. `app/core/security.py` still has older role-based helpers (`get_current_admin`, `require_roles`, `scoped_query`); prefer the capability path for new code.

Capabilities are backend-authoritative on the frontend too. The frontend fetches its resolved set from `GET /api/me/capabilities` (`resolve_nav_capabilities`, org-pruned only) and uses it for coarse nav/affordance gating; `frontend/lib/capabilities/` holds small predicates over that set, not a copy of `ROLE_CAPABILITIES`. Anything per-resource ("can I manage *this* event") must come from a policy in the backend response, the way authoring-policy does — never from client-side org or role comparisons. Known violation to remove: `canManageEvent` on the two events pages.

Enforced today: `content:read`/`content:write` (targets, anchors, sensors), `event:read`/`event:manage` (events, enrollment), `experience:*` (authoring), `play:access`/`play:submit` (sessions). Tenant isolation is `require_same_org()` plus org-identity checking inside `assert_has_capability`; only `super_admin` is cross-org.

### Sessions (play)

A participant starts a session with `POST /api/sessions/` (`play:access`), which inserts a `queued` row in `experience_sessions`. `runtime/session_worker.py` claims queued sessions up to `proxmox_nodes.max_concurrent_sessions` and provisions them (`queued → starting → running → stopping → stopped/error`); `runtime/reconciler.py` reclaims stale claims and cleans up orphaned VMs. At most one active session per participant (partial unique index). `session_events` is an append-only timeline beside the state column. The browser console is noVNC talking to `app/routes/console_proxy.py`, a WebSocket relay that holds the Proxmox credentials server-side — the browser never talks to Proxmox. The completion view reads `GET /api/read/sessions/{id}/completion`. Design: `docs/design/play_and_evidence.md`, `docs/design/evidence_model.md`.

### Runtime provisioning is layered and repository-backed

`runtime/` separates planning from execution: `session_allocator.py` (pick node/IPs/bridge) → `deployment_plan.py` → `session_provisioner.py` (orchestrates `proxmox_client.py` clone, `zeek_provisioner.py` sensor, `traffic_mirror.py` port mirroring). DB access goes through `runtime/repositories/*` and `runtime/uow.py` (unit of work), kept separate from the `app/` SQLAlchemy models. VMs progress through explicit allocation states (planned → cloning → configured → starting → running / error). Provisioning is driven by JSON in `config/` via `config_loader.py`.

### Economy (ClassCoin)

`app/services/economy.py` + `app/routes/economy.py` (migration 039) talk to the resource servers of the `classcoin` repo (its `docs/module_api.md` is the contract). ForgeRange owns the roster: any code that makes, renames or removes a player login must call `economy.sync_soon(db, org_id, by)` after its commit. A player's wallet address is learned from whichever server changed it since the last send (`seen_addresses`), then copied to the rest. Tokens stay on the server, Fernet-encrypted.

### Models

SQLAlchemy 2.0, all tables under `schema="forgerange"`, UUID PKs. Every model must be imported in `app/models/__init__.py` (order matters — Target before Event, etc.) so relationships resolve on the shared `Base` registry. Models are one-file-per-entity under `app/models/` (hand-written, conform to the DB — see the Database section). Secrets (Proxmox passwords) are Fernet-encrypted via helpers in `security.py`; `FORGERANGE_FERNET_KEY` must be set or the app refuses to boot.

### Frontend API access

All backend calls go through `frontend/lib/api/client.ts` (`apiFetch` + `get/post/put/del`), which uses `credentials: "include"` — auth is an HttpOnly `session` cookie carrying the JWT. Base URL comes from `NEXT_PUBLIC_API_BASE_URL`; never hardcode it in components. Per-domain typed wrappers live alongside in `frontend/lib/api/`. Their types are hand-written and can drift from the backend schemas (known case: `ExperienceOut` on the frontend declares `lifecycle_state`, `org_id`, `updated_at`, which the backend does not return) — check the Pydantic schema, not the TypeScript type, when in doubt.

### Frontend design system

Two themes coexist until the restart: the older admin theme (shadcn + `--fr-*` neon tokens in `globals.css`) and the competition theme (`comp-*` tokens, `frontend/components/competition/`: `Panel`, `HexBadge`, `PhaseStepper`, `StatusPill`, `SectionHead`, `CompletionTimeline`), used by `/events` and `/sessions`. The competition theme is the direction; do not add new neon/`fr-*` usage.

Locked design rules (2026-11-16). Where `docs/design/event_surface.html` disagrees, the mockup is wrong:

- **Green means territory held, nothing else.** Not success, done, running, connected, or awarded.
- **The hex shape is for teams and territory only.** Not buttons, avatars, tabs, or decoration.
- **Team colours are never green, chartreuse, or amber** (amber is the signal colour).
- **The five narrative acts of an incident have no component.** They need a backend model that does not exist yet; do not build them against event phases. **Event phases use `PhaseStepper`** (Set up, Live, Debrief), moved only by the defense clock.

Existing code still breaks these in places (listed in the audit); fix on contact or in the restart, do not copy.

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

- New CRUD module = migration/model + Pydantic schemas (`<Entity>Base/Create/Update/Out`, `from_attributes = True`) + `app/routes/<entity>.py` + `include_router` in `app/main.py`. `app/README.md` §4 has the full checklist and matches current practice for the backend parts; its frontend sections (the `app/api/<entity>/route.ts` proxy routes) describe a structure that no longer exists. The `docs/frontend/*` "canon" documents are likewise pre-2026-07 and stale.
- `main.py` router wiring is verbose and partly commented-out — when adding a route, add both the import and the `include_router` call, and verify with `scripts/assert_backend.py` which checks endpoint presence against the API spec.
- Read-only projections live under `app/routes/read/` and `app/schemas/read/`; they are deliberately immutable and covered by `assert_step12_read.py`.
