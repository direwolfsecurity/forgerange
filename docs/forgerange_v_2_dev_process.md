# ForgeRange V2 — Development Process

## Purpose
Make development **predictable, low-entropy, and safe**.

---

## The Feature Inventory Block (Required)

Every new feature or thread begins with this checklist:

1. Canonical documents referenced
2. Existing DB tables identified
3. Existing models and schemas identified
4. Existing routes confirmed via OpenAPI
5. Existing frontend pages identified
6. Tests required or affected
7. Explicit out-of-scope confirmation

No code is written before this block is complete.

---

## Thread Reset Protocol

When a thread becomes long or unfocused:

1. Reference MVP doc
2. Reference System Inventory
3. Declare current phase
4. State exact feature slice

Then continue.

---

## Agentic Code Rules

All automated or agentic changes must:

- Respect canonical docs
- Use service-function APIs only
- Avoid implicit lifecycle logic
- Never invent routes or tables
- Update tests when contracts change

---

## Tests as Governance

- Pytest locks policy and lifecycle semantics
- Golden tests change **before** engine logic
- No silent contract changes

---

## Specs Migration Policy

- `/specs` is transitional
- Canonical content moves into `/docs`
- Deprecated specs are marked explicitly

---

## One-Sentence Rule

> **ForgeRange favors clarity and correctness over convenience.**

---

## Appendix A — Capability Onboarding Checklist (Canonical)

This checklist is migrated from legacy `/specs` and is now **authoritative** for V2.

### When adding a new capability domain

#### Frontend (Lib & Nav)
- Extend `Capability` union type
- Add domain capabilities to `resolveCapabilities` presets
- Prune domain capabilities when scope IDs are absent
- Create domain helpers (e.g. `canReadOrgs`, `canManageOrgs`)
- Pages must never inline capability logic

#### Backend Policy Layer
- Every domain has semantic helpers in `core/policies.py`
- Routes never call `assert_has_capability` directly inside business logic
- No `require_roles` usage in V2 routes

#### Backend Routes
- Use `get_current_user` only
- Enforce capabilities via helpers + scope IDs
- Platform-only actions must be explicit
- Enforce `assert_same_org` where applicable

#### Frontend Usage
- Use `AppShell` as the single capability source
- Derive booleans via helpers
- Gate UI only (backend remains authoritative)

#### Domain Grouping Rule
- Capabilities are grouped by **domain**, not entity:
  - Users → `directory.ts`
  - Teams → `teams.ts`
  - Orgs → `orgs.ts`
  - Infra → `infra.ts`
  - Platform → `platform.ts`

This avoids:
- duplicate logic
- capability sprawl
- confusing imports

