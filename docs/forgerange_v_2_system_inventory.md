# ForgeRange V2 — System Inventory

> This document captures **what exists right now**. It is descriptive, not aspirational.

---

## Backend Inventory

### Route Organization (Observed)
- `app/routes/` — primary write + mixed routes
- `app/routes/read/` — explicit read-side endpoints

> Note: There is no `routes/write/` directory. Write routes live alongside other domain routes.

### Domain Areas (Non-Exhaustive)
- Organizations
- Users (Directory)
- Teams
- Team Roles / Membership
- Experiences
- Authoring Frameworks
- Anchors
- Targets
- Target Instances
- Proxmox Nodes
- Validation (read-side)
- Authoring Policy (read-side)

### Schemas
- Located under `app/schemas/`
- Schemas exist for users, orgs, teams, experiences, authoring frameworks, anchors, targets, etc.

### Validation & Policy
- Validation engine exists and is read-side only
- Authoring policy engine is capability-aware and test-locked

---

## Frontend Inventory

### Canonical Authenticated Root
- `frontend/app/(authed)/`

### Admin Pages (Observed / Canonical)
- `/admin/orgs`
- `/admin/users`
- `/admin/teams`
- `/admin/team-roles`
- `/admin/targets`
- `/admin/experiences`
- `/admin/experiences/[experienceID]/authoring`
- `/admin/anchors`
- `/admin/events`
- `/admin/proxmox`

### Authoring UI Libraries
- `frontend/lib/authoring/`
  - Types
  - Adapters
  - Guards

### Explicitly Ignored / Legacy
- `frontend_old/` — legacy code, not authoritative

---

## Capability Surface

### Backend Enforcement
- Capability resolution via context (org/event/team)
- Enforcement via assertions in routes

### Frontend Affordances
- Capabilities injected once at shell level
- UI renders derived booleans only

---

## Known Structural Inconsistencies

- Mixed read/write route placement
- Legacy frontend directory still present
- Some schemas and routes may be underutilized

> These are documented, not fixed, in V2 unless blocking MVP.

---

## Inventory Status

- Derived from repository tree
- To be upgraded with OpenAPI and DB schema snapshots

