# ForgeRange V2 – Frontend & API Reference (Canonical)

> **Status:** AUTHORITATIVE
>
> This document defines the *actual*, working architectural contracts for the ForgeRange V2 frontend.  
> It exists to prevent drift, incorrect assumptions, and agentic hallucination.
>
> If code or guidance conflicts with this document, **this document wins**.

---

## 1. Frontend Architecture Overview

ForgeRange V2 frontend is built on:

- **Next.js (App Router)**
- **Client-side data access via domain APIs**
- **Explicit lifecycle-driven UI (no magic automation)**

The frontend is intentionally conservative and explicit to support:

- cyber-range safety
- instructor control
- long-lived agentic development

---

## 2. API Access Model (MANDATORY)

### 2.1 Service-Function Pattern

The frontend **does NOT** use an axios-style API client.

❌ **Forbidden**
```ts
api.get("/api/orgs");
```

✅ **Required**
```ts
api.listOrgs();
```

All backend interaction happens through **domain-specific API modules** in:

```
frontend/lib/api/
```

Each module exposes *named async functions*.

Authorization decisions are **never inferred in components** and must be derived from **shell-provided capabilities**.

---

## 3. HTTP Transport Layer

### 3.1 Location

```
frontend/lib/api/client.ts
```

This file is the **only place** that:

- constructs URLs
- sets headers
- handles cookies / credentials
- parses FastAPI error responses

### 3.2 Exposed Primitives

```ts
get(path)
post(path, data)
put(path, data)
del(path)
```

⚠️ These are **low-level primitives**.

They are **ONLY** to be used by API modules — never directly in components.

---

## 4. API Modules

### 4.1 Structure

Each domain has one API file, e.g.:

```
orgs.ts
teams.ts
users.ts
proxmox.ts
targetInstances.ts
```

Each module:

- imports from `./client`
- owns one backend domain
- returns typed data

Example (canonical):

```ts
export const orgsApi = {
  listOrgs: () => get<Organization[]>("/api/orgs"),
  getOrg: (id) => get<Organization>(`/api/orgs/${id}`),
};
```

---

## 5. API Barrel Export (CRITICAL)

### 5.1 Canonical Import Path

All components **must import from the barrel**:

```ts
import { api } from "@/lib/api";
```

❌ **Do not deep-import** API modules:
```ts
// NOT ALLOWED
import { getTargetInstance } from "@/lib/api/targetInstances";
```

### 5.2 Barrel Definition

```
frontend/lib/api/index.ts
```

```ts
export const api = {
  ...authApi,
  ...orgsApi,
  ...teamsApi,
  ...usersApi,
  ...proxmoxApi,
  ...targetInstancesApi,
};
```

If a function is not reachable via `api.*`, it is considered **non-public**.

---

## 6. Hooks Policy

ForgeRange **does not maintain a global `hooks/` directory**.

Reasons:
- hooks are view-specific
- global hooks encourage leaky abstractions
- polling behavior is UI-owned

### 6.1 Allowed Patterns

- inline `useEffect`
- component-local hooks
- page-local logic

Hooks may be promoted later *only* if reused verbatim.

---

## 6.2 Authorization & Capabilities (Frontend)

ForgeRange V2 frontend authorization is **capability-based**.

### Source of Truth

- User identity, scope, and capabilities are resolved **once** at the shell level.
- These values are provided to the application via `AppShell`.

```ts
<AppShell
  me={me}
  scopeContext={scopeContext}
  capabilities={capabilities}
>
  {children}
</AppShell>
```

### Access Pattern (MANDATORY)

Pages and components **must not**:

- inspect user roles directly
- re-resolve capabilities
- invent global hooks (`useMe`, `useScopeContext`, etc.)
- inline authorization logic

Instead, components consume **derived booleans** from centralized helpers.

Canonical helpers include:

- `canReadUsers(capabilities)`
- `canWriteUsers(capabilities)`

❌ **Forbidden**
```ts
if (canWriteUsers) {
  ...
}
```

✅ **Required**
```ts
const canWrite = canWriteUsers(capabilities);
if (canWrite) {
  ...
}
```

Frontend authorization exists **only to control UI affordances**.

> **Backend capability enforcement is authoritative.**

---

## 7. Lifecycle & Orchestration Rules

### 7.1 TargetInstances

- Creating a TargetInstance **does NOT provision infrastructure**
- Provisioning is **explicit** via:

```
POST /api/provision/instances/{id}
```

- UI must reflect backend state exactly:

```
pending → provisioning → running | error
```

The frontend never infers infrastructure state.

---

## 8. Error Handling Contract

- All API errors throw `Error`
- FastAPI `detail` is preserved
- 401 errors surface as `"unauthorized"`

Components are responsible for:

- user messaging
- retry UX
- visibility control

---

## 9. Agentic Development Rules

All agentic or automated changes **must**:

1. Use API service functions
2. Import only from `@/lib/api`
3. Avoid raw fetch / axios
4. Respect explicit lifecycle transitions
5. Never introduce background automation without design approval

---

## 10. Golden Rule

> **ForgeRange favors correctness, clarity, and safety over convenience.**

If something feels implicit, magical, or automatic — it is probably wrong.

---

**This file is canonical.**  
Update it intentionally and infrequently.
