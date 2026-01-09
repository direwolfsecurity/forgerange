# ForgeRange V2 — Frontend Authoring Architecture (Authoritative)

This document defines the **canonical frontend architecture** for Experience Authoring in ForgeRange V2.

It exists to prevent repeated integration errors when adding new frontend domains (such as `authoring`) and to ensure consistency across human and agentic development.

If frontend code compiles but violates this document, it is still considered **incorrect**.

---

## 1. Core Principle

> **Frontend authoring code renders policy. It does not infer policy.**

All lifecycle state, enablement, blocking, and reasoning:
- is computed server-side
- is returned via read-side endpoints
- is rendered verbatim by the UI

The frontend must never:
- reimplement lifecycle rules
- infer permissions
- guess enablement
- embed business logic

---

## 2. Domain Separation (Mandatory)

Every frontend domain must have **three explicit layers**:

```
lib/<domain>/        → types + contracts
lib/api/<domain>.ts → transport-only API functions
components/<domain>/ → pure render components
```

For authoring:

```
lib/authoring/
lib/api/authoring.ts
components/authoring/
```

No layer may skip or collapse into another.

---

## 3. `lib/authoring` (Contract Layer)

### Purpose

`lib/authoring` defines the **authoritative TypeScript contract** between:
- backend authoring policy
- frontend UI rendering

It must mirror backend response shapes **exactly**.

### Rules

- Types only (no logic)
- No imports from React or Next
- No assumptions about UI behavior

### Required Structure

```
lib/authoring/
├── index.ts
└── types.ts
```

`index.ts`:

```ts
export * from "./types";
```

### Usage

```ts
import type { AuthoringPolicy, AuthoringLifecycle } from "@/lib/authoring";
```

Deep imports (e.g. `@/lib/authoring/types`) are discouraged.

---

## 4. API Layer (`lib/api/authoring.ts`)

### Purpose

This layer:
- owns URLs
- owns HTTP verbs
- owns transport concerns

Components must never reference URLs directly.

### Rules

- Import HTTP primitives only from `client.ts`
- Export **named async functions**
- Return domain objects, not HTTP responses

### Example

```ts
import { get } from "./client";
import type { AuthoringPolicy } from "@/lib/authoring";

export async function getAuthoringPolicy(experienceId: string) {
  return get<AuthoringPolicy>(
    `/api/read/experiences/${experienceId}/authoring-policy`
  );
}
```

### Forbidden

```ts
api.get(...)
fetch(...)
axios.get(...)
```

---

## 5. API Barrel (`lib/api/index.ts`)

All API functions must be exported through the API barrel.

### Required

```ts
import * as authoringApi from "./authoring";

export const api = {
  ...authoringApi,
};
```

If a function is not reachable via `api.*`, it is considered **non-public**.

---

## 6. Component Layer (`components/authoring`)

### Purpose

Components:
- receive already-computed policy
- render state, enablement, and reasons
- do not fetch data

### Rules

- All components must be client components
- No component may call the API directly
- No component may infer lifecycle or permissions

---

## 7. Barrels Are Mandatory for Client Components

Any component directory imported via `@/components/...` **must** have a barrel.

### Required Structure

```
components/authoring/
├── index.ts
├── LifecycleHeader.tsx
├── FacetEditor.tsx
├── ExplainPanel.tsx
└── ReasonBits.tsx
```

`index.ts`:

```ts
export { LifecycleHeader } from "./LifecycleHeader";
export { FacetEditorCard } from "./FacetEditor";
export { ExplainPanel } from "./ExplainPanel";
export { DisabledReasons } from "./ReasonBits";
```

### Required Import Pattern

```ts
import { LifecycleHeader, ExplainPanel } from "@/components/authoring";
```

### Forbidden

```ts
import { DisabledReasons } from "@/components/authoring/ReasonBits";
```

---

## 8. Page-Level Data Flow

Pages are responsible for:

- calling API functions
- storing policy in state
- passing policy into components

Components must remain **pure renderers**.

### Example

```ts
const policy = await api.getAuthoringPolicy(experienceId);
setPolicy(policy);
```

No `.data`. No casting. No URLs.

---

## 9. Testing Philosophy (V2)

- Backend policy correctness → pytest (authoritative)
- Frontend correctness → TypeScript + contract adherence
- No UI snapshot tests until mutations exist (Step 5+)

If TypeScript blocks a pattern, it is intentional.

---

## 10. Common Failure Modes (Do Not Repeat)

❌ Deep-importing client components without a barrel  
❌ Calling `api.get()` or using HTTP verbs in components  
❌ Using `.data` on API results  
❌ Reimplementing lifecycle or enablement logic in React  
❌ Letting UI infer permissions

---

## 11. One-Sentence Rule (Memorize This)

> **Authoring UI renders truth; it never decides truth.**

---

## Status

This document is:

- authoritative
- binding for ForgeRange V2
- aligned with backend policy and validation

Update only with architectural intent and corresponding tests.
