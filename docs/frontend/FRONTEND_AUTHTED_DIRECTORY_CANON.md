# ForgeRange Frontend – Canonical `(authed)` Directory Structure

**Status:** Canonical  
**Scope:** ForgeRange v2 frontend  
**Framework:** Next.js App Router  

This document defines the authoritative directory layout for all authenticated UI in ForgeRange v2.

---

## Root `(authed)` Layout

/frontend/app/(authed)/
- layout.tsx        – Authenticated shell (nav, guards, user context)
- page.tsx          – Authenticated landing/dashboard
- admin/            – Administrative interfaces

---

## Admin Section

/frontend/app/(authed)/admin/
- page.tsx          – Admin landing
- anchors/page.tsx
- events/page.tsx
- experiences/[experienceID]/authoring/page.tsx
- orgs/page.tsx
- proxmox/page.tsx
- targets/page.tsx
- team-roles/page.tsx
- teams/page.tsx
- teams/[id]/members/page.tsx
- users/page.tsx

---

## Canonical Rules

1. **Never introduce `/frontend/app/app`**
2. All authenticated pages MUST live under `(authed)`
3. Dynamic params use `camelCase` consistently (e.g. `experienceID`)
4. One `page.tsx` per route folder
5. No business logic in pages – data comes from lib/api + lib/authoring

This structure is non-negotiable for v2.
