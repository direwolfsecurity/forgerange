# ForgeRange V2 — Anchor Inspection Page
## Errors Encountered & How to Avoid Them (Postmortem)

This document captures the **actual errors made**, **why they happened**, and the **canonical fixes** so future pages do not repeat the same failure modes.

This is not a Next.js tutorial.
This is ForgeRange reality.

---

## 1. Route Params Were `undefined`

### ❌ Symptom
Backend requests looked like:

```
/api/read/experiences/undefined/participants/undefined/anchors
```

Frontend logs showed:

```
PARAMS { experienceID: undefined, participantID: undefined }
```

### 🔥 Root Cause
**Mismatch between directory names and param access.**

Filesystem:
```
/admin/experiences/[experienceID]/participants/[participantID]/anchors
```

But code originally used:
```ts
params.experience_ID
params.participant_ID
```

### ✅ Canonical Rule
**Route param names must match folder names exactly — case and spelling.**

### ✅ Correct Pattern
```ts
export default function Page({
  params,
}: {
  params: { experienceID: string; participantID: string };
}) {
  const { experienceID, participantID } = params;
}
```

### 🧠 ForgeRange Rule
> If a param is `undefined`, **stop immediately**.  
> Do not debug the API. The router is lying to you.

---

## 2. Using React Hooks in a Server Component

### ❌ Symptom
Build error:
```
You're importing a component that needs `useEffect`.
This React Hook only works in a Client Component.
```

### 🔥 Root Cause
`page.tsx` defaulted to a **Server Component**, but used:
- `useEffect`
- `useState`
- API calls

### ✅ Canonical Fix
**Split server routing from client logic.**

#### `page.tsx` (server)
```ts
import AnchorInspectionClient from "./AnchorInspectionClient";

export default function Page({ params }: PageProps) {
  return (
    <AnchorInspectionClient
      experienceID={params.experienceID}
      participantID={params.participantID}
    />
  );
}
```

#### `AnchorInspectionClient.tsx`
```ts
"use client";
```

### 🧠 ForgeRange Rule
> `page.tsx` = routing + param validation  
> `*Client.tsx` = hooks, effects, API calls

Never mix them.

---

## 3. Type Mismatch: `AnchorAwardTrace` vs `AnchorTraceRow[]`

### ❌ Symptom
TypeScript error:
```
Type 'AnchorTraceRow[]' is not assignable to type 'AnchorAwardTrace'
```

### 🔥 Root Cause
Frontend assumed:
```ts
getAnchorTrace(): AnchorAwardTrace
```

Backend actually returns:
```ts
AnchorTraceRow[]
```

### ✅ Canonical Fix
**Believe the read API — not your mental model.**

```ts
const [traces, setTraces] =
  useState<Record<string, AnchorTraceRow[]>>({});
```

```ts
const rows = await api.getAnchorTrace(anchorAwardId);
setTraces((prev) => ({
  ...prev,
  [anchorAwardId]: rows,
}));
```

### 🧠 ForgeRange Rule
> Read endpoints return **observations**, not aggregates.

---

## 4. Confusing `anchor_id` with `anchor_award_id`

### ❌ Symptom
Trace endpoint didn’t load or returned empty results.

### 🔥 Root Cause
`getAnchorTrace()` expects:
```
anchor_award_id
```

But UI passed:
```
anchor_id
```

### ✅ Canonical Mapping
| Concept | ID |
|------|---|
| Anchor definition | `anchor_id` |
| Award instance | `anchor_award_id` |
| Evidence | `evidence_record_id` |

### 🧠 ForgeRange Rule
> If something happened in time, it has its **own ID**.

---

## 5. `string | undefined` Passed Where `string` Was Required

### ❌ Symptom
TypeScript error:
```
Argument of type 'string | undefined' is not assignable to parameter of type 'string'
```

### 🔥 Root Cause
Optional fields were passed without guarding.

### ✅ Canonical Fix
Gate on presence:
```ts
if (!a.evidence_record_id) return;
```

### 🧠 ForgeRange Rule
> Optional means optional. UI must prove existence.

---

## 6. 422 Errors That Looked Like Backend Failures

### ❌ Symptom
```
422 Unprocessable Entity
```

### 🔥 Root Cause
Backend validation correctly rejected invalid IDs.

### 🧠 ForgeRange Rule
> 422 is a **contract violation**, not a crash.

---

## 7. Guessing Instead of Inspecting Reality (Meta-Error)

### 🔥 Root Cause
Reasoning from memory instead of reading:
- route files
- API files
- schemas

### 🧠 ForgeRange Rule
> Reality lives in code, not intent.

---

## Canonical Preflight Checklist

- [ ] Folder names == param names
- [ ] `page.tsx` has no hooks
- [ ] Client component marked `use client`
- [ ] Read API types imported directly
- [ ] Correct ID used (definition vs instance)
- [ ] Optional fields gated
- [ ] 422 treated as caller bug

---

This page was hard **because it was honest**.
That’s why it works.

