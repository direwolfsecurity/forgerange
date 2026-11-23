# ForgeRange cleanup + database-first adoption — Claude Code brief

## What we decided (context)

The live PostgreSQL schema on `192.168.100.200` is the real asset: 58 coherent,
constraint-rich tables, currently empty (verified `n_live_tup = 0` everywhere).
We are **keeping the database and the backend** — not resetting. The backend is
well-designed and stays. This pass removes application-layer sediment and adopts
the DB as authoritative. The **frontend is known-not-ready and is out of scope
here** — it gets its own effort later.

Key verified facts driving this plan:
- **Alembic never ran against this DB** (`alembic_version` absent). The files in
  `migrations/versions/` are orphans — they do NOT describe the live schema.
  Delete them; there is nothing to baseline or preserve.
- The schema is the only complete source of truth. The three specs in `docs/`
  are authoritative but cover well under half of it — do NOT regenerate schema
  or models from specs.

## Operating rules (apply to every tier)

1. The governance harness is the gate: `bash scripts/check_all.sh` must be green
   after each tier. A failed assert is a real regression — stop and back out,
   don't push through.
2. The `forgerange-db` MCP connection is **read-only**. Never write through it.
3. The only DB writes in this whole pass are the schema dump's downstream steps,
   and those use the **owner role via `MIGRATION_DATABASE_URL`**, never the MCP.
   (Actually, adoption below needs no schema writes at all — see Tier 1.)
4. Do **not** regenerate `app/models/` with sqlacodegen. Those hand-written
   models encode structure the generator can't see and already match a schema
   the specs don't describe. Use sqlacodegen only as a drift-checker if asked.
5. Do **not** touch the dual import-root / pytest-namespace conventions this
   pass (see "Out of scope"). They work and the harness enforces them.
6. Do **not** deep-clean or rebuild the frontend this pass beyond the one dead
   directory in Tier 0.

---

## Tier 0 — Safe deletions + doc truth (no logic change)

Confirmed-dead artifacts and stale docs. Nothing here changes runtime behavior.

- Delete `frontend_old/` (dead, superseded by `frontend/`).
- Delete `app/models/base_models.py` if it is the stale file `app/README.md`
  references (verify nothing imports it first).
- Fix `app/README.md` where it points at `base_models.py` — models are now
  one-file-per-entity under `app/models/`.
- Rewrite the stale top-level `README.md` (it's a Phase-1 scaffold with the wrong
  dirs and ports). Make it match current layout, or replace it with a short
  pointer to `CLAUDE.md` + `docs/`.

**Checkpoint:** `bash scripts/check_all.sh` green (backend asserts + frontend
assert). Commit as one "remove dead files, fix stale docs" change.

---

## Tier 1 — Adopt database-first (remove the two schema-authoring mechanisms)

This is an *adoption*, not a migration — the live schema already is the truth.

1. Dump the live schema to `db/schema.sql` (read-only op):
   ```
   pg_dump --schema-only --no-owner --no-privileges \
     -h 192.168.100.200 -U forgerange -d forgerange \
     -n public -n purser -n forgerange > db/schema.sql
   ```
   Commit this as the source of truth.
2. Remove `Base.metadata.create_all()` from `app/main.py` so the app stops
   authoring schema on boot. Verify the app still boots and serves.
3. Delete Alembic outright: `alembic.ini` and `migrations/versions/`. Remove the
   `alembic` dependency from requirements. Confirm nothing imports alembic.

No baseline file, no ledger stamp. `db/migrations/` stays empty until the first
real forward change; `db/apply.sh` creates `forgerange.schema_migrations` lazily
on its first run. (Note: `db/migrations/README.md` should say schema.sql is the
full current state that fresh installs load, and numbered migrations exist to
move *already-deployed* DBs forward — re-dump schema.sql after each change. The
fresh-install-replay story is a packaging-phase concern, out of scope now.)

**Checkpoint:** app boots without create_all, `bash scripts/check_all.sh` green.
Commit as "adopt database-first: schema.sql as truth, remove create_all + Alembic."

---

## Tier 2 — Reconcile `main.py` router wiring (mechanical)

`app/main.py` has verbose, partly commented-out router wiring. For each route
that should exist per the API spec: ensure both the import and the
`include_router(...)` call are present; remove genuinely dead/commented lines.
Let `scripts/assert_backend.py` (endpoint presence vs API spec) drive what
"should exist" — make that assert pass, don't guess.

**Checkpoint:** `python scripts/assert_backend.py` (or via `check_all.sh`) green.
Commit separately.

---

## Tier 3 — Capability vocabulary (do only if it stays a clean rename)

Verified: capabilities are **code-only** (no DB table) — all in
`app/core/capabilities.py`. Three docs use three vocabularies (`event:manage`
vs `experience:write` vs `super_admin`). Canonical target is the API spec
(`forgerange_v2_api_spec.md`), which is declared authoritative:
`directory:*`, `org:*`, `teams:*`, `event:*`, `infra:*`, `analytics:*`,
`platform:admin`.

Align the capability STRINGS in code to that one vocabulary and document the
canonical list in `capabilities.py`. **Stop and report if** this collides with
the `events`-vs-`experiences` duality (both tables exist; `events` is the older,
leaner one). Merging those is a design decision, NOT part of this pass — do not
attempt it. If the rename entangles with that duality, defer the whole tier.

**Checkpoint:** `cd app && python -m pytest` + `check_all.sh` green. This tier is
optional for unblocking code — defer it if it's not clean.

---

## Out of scope this pass (explicitly do NOT do)

- **Import-root / pytest-namespace unification.** The `authoring.policy` vs
  `app.foo` split and the strict namespace rules are entangled and harness-
  enforced. Leave them. Revisit as a dedicated decision later.
- **Frontend cleanup or rebuild** (beyond deleting `frontend_old/`). It's
  known-not-ready and deserves its own effort — possibly a rebuild — not a
  patch-up folded into backend cleanup.
- **Regenerating schema or models from specs or sqlacodegen.**
- **Merging `events` and `experiences`.**

---

## Install into CLAUDE.md after Tier 1

Replace the "Database — two mechanisms" section with this (it's now true):

```markdown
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
```

## Done criteria

Tiers 0–2 committed, `check_all.sh` green, app boots clean, CLAUDE.md updated.
At that point the contradictions are gone and the guardrails are true — proceed
to the eight-module feature build on top of the clean, adopted schema.

---

# STATUS — updated 2026-07-01

Living record. This section supersedes the intent above with what actually
landed. Read this first in future sessions.

## Completed

| Commit    | Tier | Landed                                             |
|-----------|------|----------------------------------------------------|
| `554cbb8` | 0    | Gate repair + dead-file/doc cleanup                |
| `61a27dd` | 1    | Database-first adoption (schema.sql, no create_all, Alembic removed) |
| `ab70aba` | 2    | Router-wiring reconciliation                       |

`check_all.sh` green, app boots clean.

## Beyond-brief findings (resolved)

These were discovered during execution and fixed. Two of them change **what a
green harness now guarantees** — worth understanding before trusting the gate.

1. **`assert_step12_read` was over-frozen.** Its exact read-surface freeze had
   fallen behind two legitimate GET-only, response-model-backed authoring read
   routes (`authoring-policy`, `dimensions`). Resolved by adding them to the
   golden set — the sanctioned "update the freeze deliberately" path — not by
   deleting working endpoints.
2. **`assert_backend` was passing vacuously.** Its regex expected a bold
   `**GET /path**` format the canonical spec never used, so it parsed zero
   routes and asserted nothing. Fixed the regex to the spec's real
   `METHOD /api/...` format. It now checks **14 concrete spec routes** against
   the app (all present). Tier 2 became a real reconciliation because of this.
3. **`db/schema.sql` was gitignored** by a blanket `*.sql` rule in the root
   `.gitignore` — the database-first source of truth couldn't be committed, and
   future `db/migrations/*.sql` would have been silently dropped. Root
   `.gitignore` is WIP (leave-alone), so resolved with a scoped `db/.gitignore`
   that re-includes db SQL files. Root untouched.
4. **`base_models.py` already gone; `alembic` never a real dependency.** Those
   brief steps reduced to a doc fix and a grep-confirm.

**Net effect on the gate:** green now means 14 spec routes are actually verified
present AND the read surface is frozen to the correct, current route set. Before
this pass, one assert was too tight and one was a no-op — green was misleading.

## Tier 3 — DEFERRED (open design decision)

Not attempted. Hit the brief's own stop condition: it is entangled with the
`events`/`experiences` duality, which is out of scope.

**Finding:** code uses `experience:read` / `experience:write` (not in the API
spec's `event:*` vocabulary), and the authoring-policy route already treats
experience scope as event-scoped (`event_id = experience_id`). So renaming
`experience:*` → `event:*` is not a rename — it IS the events-vs-experiences
merge decision.

**Known contained inconsistency (carrying intentionally):** the authoritative
spec says `event:*`; the running code says `experience:*`. Fine to carry, but
tracked here so it isn't rediscovered cold later.

**Open decision to make on purpose:** Are `events` and `experiences` one concept
or two? Both tables exist (`events` is older/leaner). This has schema,
capability-vocabulary, and route consequences. Resolve as its own design pass
before touching the capability strings.

---

# DECISION — Event vs Experience (resolved 2026-07-01)

**Decision: SEPARATE.** Event = multi-party container (competition, bracketed
series, exercise). Experience = single lab / scenario. An Event *contains*
Experiences. This resolves the open question logged under Tier 3.

## Evidence (from the backend audit)

- **`events` is vestigial, not fused.** Only one real FK points at it
  (`events_log.event_id`, and `events_log` is never read or written anywhere in
  the app). It has full standalone CRUD but zero frontend consumers, and
  `anchors` was already migrated off `event_id` onto `experience_id`. It's a
  parallel, earlier-generation resource the domain grew past — not entangled
  with `experiences`.
- **The seam was already designed, never built.** `app/models/event.py` carries
  the comment: *"Event should ONLY have a relationship to Experience, NOT
  TargetInstance"* — with no relationship implemented.
- **Container fields got flattened onto `experiences`** (`visibility`,
  `always_on`, `recurrence`, `max_participants`, `start/end_time`) because there
  was no level above it to hold them.
- **Cost asymmetry is decisive.** Separating is additive: a nullable `event_id`
  FK, the relationship the comment promised, and a capability-scope fix.
  Conflating would drag 13 FK relationships, the golden-tested lifecycle
  contract, and the authoring UI through a rename.

## Consequences

- **Retires the Tier 3 blocker.** The capability vocabulary/scope cleanup
  (replacing the `event_id = experience_id` alias with a real experience scope)
  is now schedulable as its own pass.
- **Defines the build:** establish the Event→Experience seam, then build
  event-level features (teams, brackets, territory control, cross-participant
  scoring) on the container.

## Deferred within this decision

Enriching the thin `events` table into a full container (org scoping,
event-level scoring, teams/brackets) is future build-out — NOT the seam itself.
The seam uses `events` as-is.

---

# STATUS — updated 2026-07-02

## Completed since the decision

- **Event→Experience seam built** (commit `b978679`, migration
  `db/migrations/001_add_experience_event_fk.sql`): `experiences.event_id`
  (nullable uuid, `FOREIGN KEY ... REFERENCES events(id) ON DELETE SET NULL`),
  plus `Experience.event` / `Event.experiences` relationships. NULL `event_id`
  = standalone lab (the default). `db/apply.sh` was written as part of this —
  it didn't exist before (`db/migrations/README.md` had said it might not yet);
  it now tracks applied files in `forgerange.schema_migrations`.
- **`experiences` model conformance** (commit `eb0a670`): the model was missing
  8 columns the live table already had (`visibility`, `always_on`,
  `recurrence`, `max_participants`, `scoring_profile_id`, `version`,
  `supersedes_experience_id`, `published_at`) plus a wrong `org_id`
  nullable/ondelete declaration. All fixed, confirmed zero remaining drift via
  a scratch sqlacodegen diff (not committed).
- Capability code was deliberately left untouched in both of the above — that
  work is this document's Tier 3, next.

## Tier 3 — DONE, reshaped by the decision (commit `a43df63`)

The decision meant the *literal* original Tier 3 plan (rename `experience:*` →
the spec's `event:*` vocabulary) would have been the wrong move: it would have
re-conflated the two concepts the decision just separated. Landed instead:

- `resolve_capabilities()` / `assert_has_capability()` gained a real
  `experience_id` parameter. The `event_id = experience_id` alias (both call
  sites: `app/core/policies.py`'s scope normalizer,
  `app/routes/read/experience_validation_routes.py`) is gone —
  `experience_validation_routes.py` now passes `event_id=experience.event_id`
  (the experience's real, possibly-null parent event) and
  `experience_id=experience_id` as its own scope.
- `experience:*` was kept as-is — it's the correct, real vocabulary for
  experience-scoped actions. Not renamed to `event:*`.
- `docs/ForgeRange_v2_API_spec.md` §0's capability table was corrected: the
  stale "event (experience)" phrasing is gone; `event:*` rows now describe the
  container scope only, and `experience:read`/`experience:write` are their own
  documented rows.
- Verified behavior change (currently unobservable): previously any experience
  access kept `event:manage`/`content:assign`/`play:access`/`play:submit`
  granted, because a non-null experience id always looked like a non-null
  event id to the pruning logic. Now those are only kept when the experience
  actually has a parent event — correct, and a no-op today since none of
  those four capabilities are enforced anywhere in the app yet.

**Regression coverage added (commit `75a6628`):** `app/tests/capabilities/` —
first test coverage for `app/core/capabilities.py`, locking the scope fix
directly against `resolve_capabilities`/`assert_has_capability` (pure, no DB,
no routes) so it can't silently regress.

Still out of scope: wiring real enforcement for the still-decorative
capabilities (`content:*`, `infra:*`, `analytics:*`, `play:*`,
`event:read`/`event:manage` themselves) — a feature decision, not a rename.

---

# DECISION — Tenant isolation (resolved 2026-07-02)

Locked decisions driving the tenant-isolation remediation pass (auth-code only,
no schema changes):

1. **`admin` is org-scoped; only `super_admin` is cross-org.** `super_admin` is
   `User.role == RoleType.super_admin` (the `"*"` wildcard / `platform:admin`).
   The pre-existing `is_admin()` bypass (treating `role==admin` as platform-wide
   in `require_same_org`/`scoped_query`/`require_user_has_org`, and in six
   route-level branches) was the core tenant-isolation bug — an org-A admin could
   read/write other orgs' data. Cross-org privilege is now keyed on
   `is_super_admin()` everywhere.

2. **Tenant-identity enforcement lives in the shared helper, secure-by-default.**
   `assert_has_capability` compares the caller's actual `org_id` to the passed
   `org_id` and rejects mismatches for non-wildcard users (super_admin exempt) —
   instead of relying on each route to remember a manual check. Capability
   scope params were previously presence-only ("some org context exists"), never
   identity-matching ("belongs to *this* org"). Resource-by-id routes whose org
   must be looked up (experiences/participants/target_instances) still resolve
   the resource's org and call `require_same_org` — that's the route pattern.
   Membership-level checks (is the caller enrolled in *this* event/experience)
   need enrollment data that doesn't exist yet — deferred to fork 1.

3. **Global (`org_id IS NULL`) targets are writable/deletable by `super_admin`
   only.** Any authenticated user may *read* a global target (matching existing
   `list_targets` behavior); org users fully manage their own org's targets;
   mutating a global/shared target is platform-admin-only.

Behavior locked by pure tests in `app/tests/security/`. Out of scope for this
pass (next): capability-gating alignment (event/infra routes still use
role-literal `get_current_admin` instead of `event:*`/`infra:*`), fork-1
enrollment features, and membership-level enforcement.

**Status — remediation complete (2026-07-03).** Landed in three tiers:
- Tier 0 (`3229831`): unauthenticated surfaces closed — targets + all subresources,
  read/frameworks bare `require_roles`, evidence per-row cross-org leak.
- Tier 1 (`d846b02`): systemic helpers — `is_super_admin` replaces the `is_admin`
  cross-org bypass in `require_same_org`/`scoped_query`/`require_user_has_org`;
  `assert_has_capability` enforces org-identity.
- Tier 2 (`9411380`): residual per-route gaps — route-level `is_admin`→`is_super_admin`
  sweep (`is_admin` retired), `require_roles` lets super_admin pass any gate,
  tenant guards added to the role-only + formerly-no-auth experience routes,
  role-only deletes guarded, two dead route files removed.

One incidental design nuance settled during Tier 2: a `TargetInstance` has no
`org_id`; its tenant derives from participant → experience, and an instance with
neither anchor is platform-admin-only (`_enforce_instance_org` in
`target_instances.py`). Global-inventory reads (`GET /api/read/dimensions`,
`GET /api/read/sensors`) remain intentionally unauthenticated per the audit's
"global catalog" classification — only the experience-*scoped* reads were guarded.

---

# DECISION — Fork 1: Teams + event enrollment (2026-07-03)

First feature on the secured auth pattern. Locked decisions:

1. **Enrollment is independent.** Event roster (`event_teams`) and experience-
   level enrollment (`experience_participants`) are separate tracks. No cascade
   FK between them — joining an event does not auto-enroll a participant in its
   experiences, and vice versa.
2. **Teams are first-class event members via a join table** `event_teams`
   (many-to-many), NOT a `teams.event_id` column. Teams are standing org entities
   that compete in many events.
3. **Events are tenant-scoped.** Nullable `events.org_id`: set = single-org event
   (same-org teams only); NULL = platform event (cross-org teams,
   super_admin-managed). Event routes move off role-literal `get_current_admin`
   onto `event:read` (reads) / `event:manage` (writes) via the secured helper —
   this closes the audit's "event:* is decorative" finding and lets instructors
   (who hold `event:manage`) manage their org's events.
4. **Org data is retained.** Organizations are marked inactive, never hard-
   deleted; all scoring/performance data is preserved. `events.org_id` therefore
   uses `ON DELETE SET NULL` (data survives even the discouraged delete path; a
   detached event becomes a super_admin-managed platform event). Follow-up (NOT
   in this fork): `delete_org` still hard-deletes — converting orgs to soft-
   delete/inactive is its own pass.

Capability note: `resolve_capabilities` prunes `event:manage` without an
`event_id` in scope; event *creation* pre-generates the event UUID and authorizes
against it (event_id is a presence flag, never identity-matched), so no
capability-layer change was needed.

Out of scope: participant-facing `play:*` routes, event scoring/territory/brackets
(`event_teams.seed`/`bracket_position` are placeholders), individual (non-team)
direct event enrollment.

---

# DECISION — Frontend Tier A: repair plumbing (2026-07-04)

Locked decisions:

1. **Capabilities are backend-fed.** The frontend consumes a resolved
   capability set from `GET /api/me/capabilities` instead of re-deriving
   `ROLE_CAPABILITIES` client-side. Ends the capability drift class the
   frontend audit found; mirrors the authoring-policy pattern (the one
   contract that never drifted, because the backend computes it).
2. **Analytics is delegated to Grafana/LRS.** In-app analytics views (metrics,
   timelines, anchor-coverage) are dropped; the backend will not build those
   routes. `frontend/lib/api/read.ts` (the dead wrapper layer for these) is
   deleted rather than repaired.

Mechanics: a new pure `resolve_nav_capabilities()` (app/core/capabilities.py)
provides org-pruned-only (not event/team-pruned) capabilities for coarse
nav/affordance gating, avoiding the trap where an absent event/experience
context would hide capabilities like `event:manage` from an instructor with no
event selected. Fine-grained per-resource gating stays in per-resource policy
responses (compute_authoring_policy).

---

# STATUS — updated 2026-11-16

Catch-up entry. The record above stops at Frontend Tier A (2026-07-04); the
work below landed after it and was previously recorded only in commit messages.

## Completed since Tier A (2026-07-03 → 07-04)

| Commit(s) | Landed |
|-----------|--------|
| `c93ada2` | **Frontend Tier B, B.0** — competition-surface design foundation: `comp-*` tokens in `globals.css`, primitives in `frontend/components/competition/` (`Panel`, `HexBadge`, `ActRail`, `StatusPill`, `SectionHead`, `DimensionStrip`). Built from a prose spec; the mockup file did not exist yet. |
| `0c2b2c7`, `3c9d064` | **Tier B, B.1** — `/events` list + detail, enroll-team dialog. |
| `152ac82` | **Pillar 1, targets** — capability-gated target authoring UI; `content:read`/`content:write` enforced on `/api/targets`. |
| `323025e` | Instructors granted `content:write`. |
| `1bd4e4b`, `0d5748f` | **Pillar 1, anchors** — anchor / rule / context-requirement authoring, backend + UI. |
| `0daa166` | **Pillar 1, sensors** — sensor + dimension-support authoring. Pillar 1 content surfaces complete. |
| `459a06c` | Design docs: `docs/design/play_and_evidence.md`, `evidence_model.md`, and the `event_surface.html` mockup. |

## Sessions slice (written 2026-07-08/09, committed 2026-11-16)

Sat uncommitted in the working tree for four months while the live backend
served it. Committed as-is on 2026-11-16:

| Commit | Landed |
|--------|--------|
| `292d0f7` | Migrations `004_add_session_events.sql`, `005_session_queue.sql`; `schema.sql` re-dumped. |
| `397c67c` | Runtime: session queue, worker, reconciler, teardown, completion, tests. |
| `a3d858d` | Evidence engine (`runtime/evidence/`) + `config/evidence` descriptors. |
| `1b083b1` | `/api/sessions` API, console WebSocket proxy, completion read route. |
| `bc3f525` | Frontend: session play, noVNC console, completion views. |

**Migration 005 was not applied until 2026-11-16.** 004 was applied
2026-07-09; 005 was written the same day but never run, so between July and
November the live backend served session routes whose `queued` state the DB
would have rejected. Applied via `db/apply.sh` on 2026-11-16 14:41 UTC;
`schema.sql` re-dumped and verified identical to the live schema. No pre-005
backup exists (`~/forgerange_pre005_2026-11-16.dump` was taken after it).

Open gaps in this slice: no systemd unit runs the session worker or
reconciler; session ownership ("is this caller the session's participant") is
only partly enforced, per the routes' own comments; nothing in the nav links to
`/sessions/*`.

## Corrections to statements above

- "Frontend is known-not-ready and out of scope" (opening context) — superseded
  by Tier A, Tier B, Pillar 1 and the 2026-11 audit.
- "58 tables … currently empty" — no longer true and not re-counted; the
  schema has grown (`event_teams`, `session_events`, `schema_migrations`) and
  holds data.
- "`db/migrations/` stays empty" — five migrations, all applied.
- "Still-decorative capabilities (`content:*`, `play:*`, `event:read`/
  `event:manage`)" (2026-07-02) — `content:read`/`content:write`,
  `event:read`/`event:manage`, and `play:access`/`play:submit` are now
  enforced. `content:assign`, `infra:*`, `analytics:*` remain decorative.
- "Analytics is delegated to Grafana/LRS" (Tier A decision 2) still stands, but
  `frontend/lib/nav/navRegistry.ts` still carries three analytics entries.
- The backend is FastAPI. (A request during the audit called it Flask.)

## Operational facts not previously recorded

- Production runs from this checkout under two systemd units:
  `forgerange.service` (uvicorn, 0.0.0.0:8000, user `forgerange`) and
  `forgerange-frontend.service` (`next start`, :3000, user `www-data`, serving
  `frontend/.next`). A build in `frontend/` is therefore a deploy.
- The live frontend build dates from 2026-07-04 and predates the sessions
  pages: `/sessions/*` is a 404 in production until the next deploy.
- The live frontend runs Next 16.0.3, which has a critical RCE advisory
  (GHSA-9qr9-h5gf-34mp). Fix is 16.4.6 (Phase 0c). **Closed 2026-11-16
  19:30 UTC** by the 0c deploy; both statements above are history.
- An SSH keypair (`yes`, `yes.pub`) was committed by accident in `5fda976`
  (2026-03-15) and pushed. Untracked and ignored in `7dfe67b`. Verified
  2026-11-16 that the key is not authorized on Proxmox (root), the DB host,
  the analytics host, or this VM, so no rotation or history rewrite was done.
  Zeek sensor VMs not checked.

---

# AUDIT + DECISIONS — Frontend restart (2026-11-16)

Full findings: `docs/frontend_audit_2026-11.md`. Summary: the frontend builds,
lints and type-checks clean; all 114 API wrapper calls match a live route by
method and path; the problems are structural (two design systems, hand-rolled
fetch state on every page, hand-written types that have drifted, a flat route
tree, a nav registry where three in four entries lead nowhere, about 2,300
lines of dead code).

Known bug from the audit, not yet fixed: the frontend `ExperienceOut` type
expects `lifecycle_state`, `org_id` and `updated_at`, which the backend schema
does not return. Every experience displays as "draft" and the anchor-page lock
for operational experiences never engages in the UI. Whether the backend
rejects those writes is Phase 0e.

## Locked

1. **Direction: restart the structure, port the working parts** — a new shell
   and feature-folder layout inside `frontend/`, carrying over the API client
   and wrappers, authoring adapters, sessions pages and the sound primitives.
   Not a blank rewrite, not a repair of the current layout. (Detailed plan
   still to be approved.)
2. **Green means territory held, nothing else.** The hex shape is for teams
   and territory only. Where `docs/design/event_surface.html` disagrees, the
   mockup is wrong.
3. **No green or chartreuse team colours; amber is not a team colour either.**
4. **Two components, not one.** `ActRail` is the five narrative acts of an
   incident; event lifecycle phases get a plain stepper.
5. Unchanged and not revisited: DB-first, plain SQL migrations via
   `db/apply.sh`, Event vs. Experience split, backend-authoritative
   capabilities, `require_same_org()` tenant isolation.

## Gaps recorded, not to be built yet

- **Narrative acts have no backend model.** `ActRail` as decided cannot be
  wired to real data until one exists. The current `ActRail` renders event
  phases and is, in effect, the stepper.
- Per-event policy in the events responses, to replace the client-side
  `canManageEvent`.

## Deferred / open

- **Framework: Next.js not yet locked.** Evaluate `output: 'export'` (static
  SPA, no Node server in production) as part of the restart — what breaks
  (middleware, rewrites, dynamic routes), workarounds, cost. Report only.
- **Phase 0 pre-work**, each step gated on approval:
  - 0a — commit the sessions slice. **Done** (commits above).
  - 0b — this record and `CLAUDE.md` brought up to date. **Done.**
  - 0c — bump `next`/`eslint-config-next` to 16.4.6 and `zod` to 4.6.7,
    `npm audit fix` (clears `source-map-js`), and
    `react-hooks/set-state-in-effect` set to `warn` (the newer plugin flags
    the load-on-mount fetch pattern on 18 pages that the restart replaces).
    **Done: committed (bef7b5f) and deployed 2026-11-16 19:30 UTC** with
    `sudo scripts/deploy_0c.sh`. The live frontend is Next 16.4.6
    (GHSA-9qr9-h5gf-34mp closed) and serves `/sessions/*`. The first run
    failed and rolled itself back (the backup sat inside `frontend/` and was
    type-checked by the build; fixed in 0380b78). An earlier version of this
    entry claimed the deploy had been run before it had.
  - 0d — release layout: a fresh clone from origin per release (no
    dependency on a dev checkout; other sites deploy from GitHub), plus
    systemd units for the session worker and reconciler. Plan only.
    Prerequisite **done** (65f7e1b): `requirements.in` (direct imports) and
    `requirements-dev.in` compiled with pip-tools into pinned
    `requirements.txt` / `requirements-dev.txt`, pinned to the versions the
    working venv ran. A fresh venv from them passes app (132) and runtime
    (53) tests.
  - 0e — operational lock test: **Done, passes.** Evidence-based lock
    (decision 2026-11-16): once any award exists against an anchor it is
    immutable; edits go to a copy with lineage (`source_anchor_id`,
    `root_anchor_id`, `version`), the copy takes the key and the original is
    retired; the operational lock stays. Migration 006 (DB triggers), 409
    guard on all write routes, `POST /api/anchors/{id}/copy`, version shown
    in the completion view. **Migration 006 applied to the live DB
    2026-11-16 19:17 UTC** (backup `~/forgerange_pre006_2026-11-16.dump`),
    `schema.sql` re-dumped and verified, branch merged to `main` (4cae620)
    and pushed. Decisions folded in the same day:
    - **Skill credit is per anchor lineage, not per version.** Everything
      that counts awards (skill evaluator, progress summary, anchor
      progress) credits the earliest award per (participant,
      `root_anchor_id`). Later-version award rows are kept as evidence and
      earn nothing. Grouping is by root, not key, because a retired key can
      be reused by an unrelated anchor.
    - **Archived experiences reject anchor writes**, the same as
      operational (403). Reuse is by copy.
    - Evaluator faults fixed on the way: the distinct-target threshold read
      a column that does not exist (now the award's evidence record); the
      progress-state insert failed when no rule was met; highest level was
      chosen alphabetically.
  - 0f — `ExperienceOut` returns `lifecycle_state` (enum), `org_id`,
    `updated_at`. **Done** (113b44e). `updated_at` is row last-modified time:
    the model attribute is misnamed `lifecycle_updated_at` but carries
    `onupdate=now()`, so any ORM update bumps it. Lifecycle-change time is
    `experience_lifecycle_transitions.occurred_at`.
  - 0g — `PUT /api/experiences/{id}` AttributeError fixed with endpoint
    tests. **Done** (82310e4).
- **0i — wire the skill evaluator into the automatic awarder.** It is only
  called from the manual `POST /api/anchors/award`, so live
  `skill_assertions` is empty. Also make it handle a skill level that has
  both rule types or neither explicitly (today `.one()` raises), and
  validate that at authoring time.
- **Authoring policy map reports archived facets as editable** while the
  API now refuses anchor writes on archived experiences. Fix
  `compute_authoring_policy`, golden test first per the contract.
- **0h — history scrub with `git filter-repo`, last step of Phase 0**
  (decision 2026-11-16: now, not at publication; force push approved).
  0c and 0e are both live as of 2026-11-16 19:30 UTC, so the hold is
  lifted; it still needs an explicit go-ahead.
  Removes `.env`, `yes`/`yes.pub`, `venv/`, `__pycache__`, `runtime/test.py`
  from all history and replaces internal IPs/hostnames. Prerequisite: the
  IP replacement also rewrites current files, and five functional files
  hardcode dev addresses (`app/main.py` CORS origin, `app/routes/evidence.py`
  LRS URL, `frontend/next.config.ts` rewrite, `frontend/lib/api/client.ts`
  fallback, `runtime/reset_experience_lab.py`, `reset_forgerange_frontend.sh`)
  — these must read from env/config first or the scrub breaks the running
  system. **Prerequisite done (170742d):** all of them now read from the
  environment (`FORGERANGE_CORS_ORIGINS`, `FORGERANGE_LRS_BASE_URL`,
  `NEXT_PUBLIC_API_BASE_URL`, `POSTGRES_URL`); `.env.example` and
  `frontend/.env.example` carry placeholders; the live `.env` gained
  `FORGERANGE_CORS_ORIGINS`. All secrets in history stay compromised
  regardless: rotate.
- **Rotation list** (everything that has been in git history): the Fernet
  key and the rest of `.env` (JWT secret, LRS credentials), and the **DB
  password**, which was also written into `runtime/reset_experience_lab.py`
  until 170742d.
- Zeek sensor VMs and their template checked for the `yes` public key
  (by the user, 2026-11-16): **clear**. The key is authorized nowhere.
- Dev-host hardening script for production lockdown.
- **Classroom / production deployment generates every secret fresh**: DB
  password, `JWT_SECRET`, Fernet key, LRS credentials, Proxmox credential.
  Nothing is carried over from this dev host. The Proxmox password is
  replaced by an **API token** per the provisioning design, which also
  removes the root password from `proxmox_nodes`.
- Backlog: encrypt `public.lrs_connections.client_secret` with Fernet (it is
  plaintext today); fold into the MultiFernet work below.
- `db/schema.sql` does not build a database from scratch: it references a
  `mitre` schema that is not in the dump (9 view errors), and it contains
  `\restrict` meta-commands that older `psql` 16.x rejects. Fine as a drift
  reference; a fresh-site install needs a bootstrap path (0d).
- **Phase 1, static-export evaluation:** `NEXT_PUBLIC_*` values are baked in
  at build time, so every site must build its own frontend. That is an
  argument for `output: 'export'` plus a runtime `config.json` (one build,
  many sites). Include in the evaluation.
- **Global experiences — plan approved 2026-11-16**
  (`docs/global_experiences_plan.md`). Decisions:
  1. The 11 NULL-org drafts ("Framework Test Experience", 2026-01-31, no
     dependent rows of any kind) are test leftovers; to be deleted by the
     user before any code treats NULL as global.
  2. `org_id IS NULL` stays the meaning of global. Creating one requires an
     explicit `global: true` from a `super_admin`; the API never falls back
     to NULL.
  3. An org's copy starts new anchor lineages (no skill credit carried from
     the original).
  4. Anyone with `content:write` may copy, instructors included.
  5. **Global events are deferred** — a future plan, for multi-school
     competitions.
  Order: cleanup → migration 007 → write sweep → participant scoping →
  open reads → copy → frontend. The tightening steps may run in parallel
  with frontend R0–R2, after 0i.
  - **Done (3cf0a47):** `_can_view_session` no longer skips the org check
    for a NULL-org experience; such sessions are scoped by the participant's
    org.
  - **Migration 007 drafted on branch `global-exp/007-schema`, not applied,
    awaiting review.** Adds `experiences.source_experience_id` /
    `source_experience_version`; changes the org foreign keys on
    experiences, events and participants from SET NULL to RESTRICT; gives
    `targets.org_id` the foreign key it never had (so deleting an org left
    dangling ids rather than publishing targets); `DELETE /api/orgs/{id}`
    answers 409. Apply and deploy the code together: old code returns 500
    instead of 409 on a refused delete.
  - Fact found on the way: `participants.org_id` is NULL for user
    participants; their org is the linked user's. Participant scoping
    (plan step 4) must resolve org that way, or the column must be
    backfilled and kept filled.
- **Frontend restart — plan approved 2026-11-16**
  (`docs/frontend_restart_plan.md`). Decisions:
  1. **Framework: Vite SPA (option C), TanStack Router** with TanStack
     Query. Next.js is left behind as part of R0/R7.
  2. First module: **Labs**.
  3. **Same-origin behind nginx.** R0 documents the session cookie flags
     (HttpOnly, Secure, SameSite) and the CSRF stance explicitly.
  4. **Performance budget for student-facing routes (Labs):** students use
     low-powered laptops. A bundle-size limit is set and checked in the
     build.
  5. A dev-only primitives preview route, excluded from production builds,
     is kept for R1.
  Starts after 0i.

## Where the session of 2026-11-16 stopped

Everything is committed and pushed; the working tree is clean.

Waiting on the user:

1. ~~Restart `forgerange.service`~~ — done 2026-11-16; the session-view
   fix (3cf0a47) is live.
2. ~~Delete the 11 NULL-org drafts~~ — done 2026-11-16; no experience has
   a NULL `org_id` now (72 remain).
3. **Review migration 007** on branch `global-exp/007-schema`, including
   whether events and participants stay in it. Then: apply, re-dump
   `schema.sql`, merge, restart (code and migration together).
4. Go-ahead for the 0h history scrub; secret rotation.

Next piece of work: **0i** (evaluator wired into the automatic awarder;
explicit handling of a skill level with both rule types or neither,
validated at authoring time). Not started. Starting points:
`app/services/anchor_awarder.py` (`award_anchors_for_evidence` creates
awards and never calls the evaluator), `app/services/skill_evaluator.py`
(`_rules_satisfied` uses `.one()` on `skill_rules`, which is unique on
`(skill_id, dreyfus_level, rule_type)`, so two rows or none both raise),
and the 10 live `skill_rules` rows.

Testing without touching the live DB: a scratch PostgreSQL 16 with
`schema.sql` + 006 + 007 runs on 127.0.0.1:55432 (user and database
`forgerange`, no password) from a scratch directory under `/tmp`. It does
not survive a reboot; rebuild it from `db/schema.sql` if it is gone. Run
suites against it with `POSTGRES_URL=postgresql://forgerange@127.0.0.1:55432/forgerange`.
Plain `cd app && python -m pytest` runs against the live DB inside
rolled-back transactions.

## Fernet key rotation plan (report only, 2026-11-16)

**What the key protects.** Exactly one column:
`forgerange.proxmox_nodes.password_encrypted` (one Fernet token per Proxmox
node). Nothing else is encrypted with it — user passwords are bcrypt hashes,
JWTs are signed with `JWT_SECRET`, and `public.lrs_connections.client_secret`
is stored in plaintext (a separate problem). All use goes through
`fernet_encrypt` / `fernet_decrypt` in `app/core/security.py`; callers are
`app/routes/proxmox.py` (encrypt on create/update, decrypt for connection
test), `runtime/proxmox_client.py` and `app/orchestrator/proxmox_provider.py`
(decrypt). The key is loaded once at import, so a key change needs a restart
of the backend and the session worker.

**Status 2026-11-24: built.** Steps 1, 2 and 5 are implemented (`app/core/fernet_keys.py`, `app/services/secret_rotation.py`, `scripts/rotate_fernet.py`, tests in `app/tests/security/`). Procedure: `docs/fernet_rotation_runbook.md`. Not yet *run* on this host. Deliberate departures from the sketch below: the script is a dry run unless `--apply` is given, and `--apply` requires `--backup-file` (old tokens, written before the commit) so rollback does not depend on a separate `pg_dump`.

**Why rotate.** The current key is in git history (`.env`). Anyone with the
repo and a database dump can recover the Proxmox root password. The Proxmox
password itself should also be changed for production; rotating the Fernet
key alone does not un-leak a password already decryptable from an old dump.

**Plan (MultiFernet, no downtime, no schema change).**

1. Code: `FORGERANGE_FERNET_KEY` becomes a comma-separated list, newest
   first. `security.py` builds `MultiFernet([Fernet(k) for k in keys])`.
   `encrypt` uses the first key; `decrypt` tries each. A single key keeps
   working unchanged, so this ships ahead of any rotation.
2. Add `scripts/rotate_fernet.py`: for each `proxmox_nodes` row,
   `MultiFernet.rotate(token)` and write it back in one transaction;
   `--dry-run` reports how many rows decrypt and with which key position.
   It writes through the owner connection, as a deliberate operator step
   (this is data, not DDL, but still not something the app does on boot).
3. Rotate: generate a new key; set `FORGERANGE_FERNET_KEY=new,old`; restart
   backend + worker; run the script; verify with the Proxmox "test
   connection" endpoint; set `FORGERANGE_FERNET_KEY=new`; restart again.
   From then on the old key decrypts nothing live.
4. Rollback before step 3's final edit is just restoring the env value;
   old tokens remain readable while `old` is in the list. Take a `pg_dump`
   of `proxmox_nodes` first.
5. Tests: round-trip with one key; token written under `old` decrypts under
   `new,old`; after `rotate`, decrypts under `new` alone and fails under
   `old` alone; garbage key in the list fails at boot with a clear error.

For a fresh production install none of this is needed: generate a new key
and enter the Proxmox credentials through the UI. Rotation matters for this
dev host and any database copied from it.


## Anchor player-facing design — PROVISIONAL (2026-11-19)

Provisional: these decisions are to be revised after an end-to-end walkthrough
of the slice. Full plan: `docs/anchor_play_slice_plan.md` (plan only, not
approved, nothing built).

- Shape: Prompt / Claim / Proof. A claim is an xAPI statement; the anchor-rule
  matcher stays the single path to an award.
- Visibility: `listed` (default), `hidden_until_earned`, `hidden_until_debrief`;
  hidden anchors are always revealed eventually, with the reason.
- Claim types v1: per-session token, observed-only, typed answer (normalized
  string / regex). Instructor attestation later.
- Proof annotates, does not gate. Exception: a flag issued to another
  participant's session never awards; recorded as a contradiction and shown to
  the instructor.
- No points on anchors, no points column. Model leaves room for later effects
  (story beat, economy tokens, territory); none built.
- Every attempt is recorded as evidence, not a penalty; rate-limited per
  participant per anchor; students see their own history.
- Events: the individual claims and is awarded; future effects apply to the team.

State at this point: 0c live; 006 applied and anchor-versioning merged; 007
unreviewed, unapplied, unmerged. 0i work is on branch
`phase0/0i-evaluator-rules` (5a3bb71 passing; bf063c2 parks three red awarder
tests); `main` clean.

### Status 2026-11-19 — anchor play slice built, not merged or deployed

Built on branch `play/anchor-slice` (backend `80b0fdb`, frontend `96ad9ef`,
0i finish `af796d9`; 0i itself also on `phase0/0i-evaluator-rules`). `main`
is unchanged. Migration 008 is **not applied**. Build record, findings and the
handover steps are in `docs/anchor_play_slice_plan.md`. Decided and done: start
session resolves play:* from the experience's event (role fallback), zero rules
match nothing (operational needs a rule per anchor), awards are once per
participant per lineage. Deferred: planting flags in the VM at clone time;
`/complete` still has the play:* bug.
