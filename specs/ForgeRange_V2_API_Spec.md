# ForgeRange V2 – Backend API Specification (Canonical)

This document defines the authoritative API contract for **ForgeRange V2**.  
It is the single source of truth for frontend ↔ backend communication.

---

## 0. Authorization Model (Global)

ForgeRange V2 uses **capability-based authorization**, not role-gated routing.

### Key principles

- Capabilities are evaluated **per request**, with optional scope:
  - organization
  - event
  - team
- **Platform administrators** (`platform:admin`) bypass all scope checks.
- Non-platform users are strictly **organization-scoped**.
- Roles exist only as **configuration presets** for capabilities.
- Frontend UI may disable actions, but **backend enforcement is authoritative**.

### Common capability families

| Capability | Meaning |
|---|---|
| `directory:read` | Read users and directory data |
| `directory:write` | Create/update/delete users |
| `org:read` | Read organization data |
| `org:manage` | Create/update/delete organizations |
| `teams:read` | View teams |
| `teams:write` | Manage teams |
| `event:read` | View events |
| `event:manage` | Manage events |
| `infra:read` | View infrastructure |
| `infra:write` | Manage infrastructure |
| `analytics:read` | View analytics |
| `analytics:export` | Export analytics |
| `platform:admin` | Platform-wide authority |

---

## 1. Authentication

### POST /api/login

Authenticate a user and set the `session` HttpOnly cookie.

```json
{
  "username": "string",
  "password": "string"
}
```

### GET /api/me

Return the authenticated user's profile.

**Response:** `UserOut`

### DELETE /api/logout

Clear the `session` cookie.

---

## 2. Organizations

Base route: `/api/orgs`

**Authorization**
- `platform:admin` → all organizations
- `org:manage` → own organization only

Endpoints:
- GET /api/orgs
- POST /api/orgs
- GET /api/orgs/{org_id}
- PUT /api/orgs/{org_id}
- DELETE /api/orgs/{org_id}

Response type: `OrgOut`

---

## 3. Teams

Base route: `/api/teams`

Authorization:
- `teams:read`
- `teams:write`

---

## 4. Users (Directory)

Base route: `/api/users`

Authorization:
- `platform:admin`
- `directory:read`
- `directory:write`

Business rules:
- Non-platform users cannot create or delete admins
- Non-platform users cannot move users across orgs

Endpoints:
- GET /api/users
- POST /api/users
- GET /api/users/{user_id}
- PUT /api/users/{user_id}
- PUT /api/users/{user_id}/password
- DELETE /api/users/{user_id}

Response type: `UserOut`

---

## 5. Proxmox Nodes

Base route: `/api/proxmox`

Authorization:
- `infra:read`
- `infra:write`

---

## 6. Events

Base route: `/api/events`

Authorization:
- `event:read`
- `event:manage`

---

## 7. Targets

Base route: `/api/targets`

Universal target model for cyber, OT, and hybrid assets.

---

## 8. Anchors

Base route: `/api/anchors`

Experience-scoped scoring and flags.

---

## 9. Schemas

All response models are defined in `/app/schemas/*`.

---

## 10. Notes

- All endpoints except `/api/login` require authentication
- Authorization is capability-based
- This document is the canonical reference for ForgeRange V2
