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
