# ForgeRange Frontend – Authoring Library Canon

**Status:** Canonical  
**Scope:** Experience Authoring UI  
**Audience:** Frontend + Backend developers  

This document defines the canonical frontend authoring architecture.

---

## Purpose

The Authoring UI is **policy-driven**.

- The frontend does NOT infer permissions
- The frontend does NOT infer lifecycle state
- The backend returns a complete authoring policy
- The UI renders exactly what the policy allows

---

## Canonical API Dependency

GET /api/read/experiences/{experience_id}/authoring-policy

The UI must not function without this endpoint.

---

## Directory Layout

/frontend/lib/authoring/
- types.ts          – AuthoringPolicy, FacetPolicy, LifecyclePolicy
- adapters.ts       – API → UI normalization
- guards.ts         – Read-only helpers (no inference)
- index.ts          – Barrel export

/frontend/components/authoring/
- LifecycleHeader.tsx
- FacetEditorCard.tsx
- ExplainPanel.tsx
- index.ts

---

## Data Flow

Backend → AuthoringPolicy → UI

No mutations occur in Step 1–4.
Saving is introduced later as explicit commands.

---

## Non‑Negotiables

- No hardcoded lifecycle checks
- No hidden UI logic
- No optimistic assumptions
- Backend is the source of truth

Violations here WILL cause desync bugs.
