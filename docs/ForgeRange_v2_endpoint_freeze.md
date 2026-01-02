# ForgeRange V2 — Endpoint Freeze File

**Status:** LOCKED  
**Applies to:** ForgeRange V2 MVP  
**Audience:** Core maintainers only

---

## Purpose

This document defines the **authorized API surface for ForgeRange V2**.

It classifies endpoints so that:
- nothing breaks,
- nothing drifts,
- nothing accidentally becomes public,
- and the V2 MVP boundary remains defensible.

This is **not** a deletion list. All endpoints remain callable internally unless explicitly removed in V3.

---

## Endpoint Classifications

Each endpoint belongs to **exactly one** category:

| Class | Meaning |
|------|--------|
| MVP_SURFACED | Required for V2 UI |
| MVP_INTERNAL | Allowed but not UI-wired |
| FROZEN_CORE | Truth-bearing write paths |
| V3_DEFERRED | Explicitly out of scope |

---

## Authentication & Identity

### MVP_SURFACED
- POST /api/login
- GET /api/me
- DELETE /api/logout

### FROZEN_CORE
- /api/users/*
- /api/orgs/*
- /api/teams/*
- /api/team-roles/*
- /api/teams/{team_id}/members/*

**Freeze rule:**  
No role semantics changes. No permission broadening.

---

## Experiences & Assignments

### MVP_SURFACED
- /api/experiences/*
- /api/experience-assignments/*
- /api/participants/*

**Freeze rule:**  
No implicit enrollment. No inferred relationships.

---

## Targets & Infrastructure

### MVP_SURFACED
- /api/targets/*
- /api/target-templates/*
- /api/target-instances/*
- POST /api/provision/instances/{id}

### FROZEN_CORE
- /api/proxmox/*

**Freeze rule:**  
Lifecycle transitions remain explicit. No background provisioning.

---

## Evidence & Telemetry

### FROZEN_CORE (CRITICAL)
- POST /api/xapi/statements

### MVP_INTERNAL
- /api/evidence/*

**Non-negotiable rule:**  
Evidence is immutable. No inferred participants or targets.

---

## Anchors & Awards

### MVP_SURFACED
- /api/anchors/*
- POST /api/anchor-awards
- GET /api/anchor-awards/*

### FROZEN_CORE
- /api/anchor-award-proposals/*

**Freeze rule:**  
Eligibility ≠ award. Manual award path must remain available.

---

## Read-Side (Steps 12–15)

### MVP_SURFACED — Learner
- GET /api/read/participants/{id}/state
- GET /api/read/participants/{id}/skills
- GET /api/read/participants/{id}/anchor-proposals
- GET /api/read/participants/{id}/timeline

### MVP_SURFACED — Instructor
- GET /api/read/experiences/{id}/participants/state
- GET /api/read/experiences/{id}/skills
- GET /api/read/experiences/{id}/timeline
- GET /api/read/experiences/{id}/anchor-coverage

### MVP_INTERNAL — Org / Team
- GET /api/read/orgs/{id}/metrics
- GET /api/read/teams/{id}/metrics

**Read-side rules:**  
GET-only. No writes. No inferred aggregation.

---

## Explicitly Deferred to V3
- /api/competitions/*
- /api/scenarios/*
- /api/story/*
- /api/leaderboards/*
- /api/replays/*
- /api/automation/*

---

## Global Freeze Rules

**Forbidden in V2**
- Schema changes
- Enum expansion
- Background workers
- Automatic awards without instructor visibility
- Score mutation

**Allowed in V2**
- Read-side composition
- UI wiring
- Assertion strengthening
- Documentation
- StoryWorld references (IDs only)

---

## Determinism Clause

Any change must satisfy:

> Can the entire system be rebuilt from zero using stored evidence and produce the same anchor awards and skill states?

If **no**, the change is rejected.
