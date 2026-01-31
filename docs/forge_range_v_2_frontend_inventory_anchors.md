# ForgeRange V2 — Frontend Anchors Inventory (Canonical)

> **Status:** Inventory Complete · Frontend-Reconciled
>
> This document captures the **current state, absences, and justified deltas** for the Anchors domain in the ForgeRange V2 frontend.
>
> Scope is strictly **inventory and delta identification**. No UI design, no feature proposals, no implementation decisions.

---

## 1. Scope & Assumptions

- Frontend: Next.js App Router (`/app`)
- Authenticated admin surface: `/app/(authed)/admin/*`
- Governance: policy-driven UI (backend-authoritative)
- Backend Anchors domain is **fully implemented and reconciled**
- MVP reference: `FORGERANGE_MVP_DEMO_EXPERIENCE.md`

---

## 2. What Currently Exists (Frontend)

### 2.1 Routes / Pages

#### `/app/(authed)/admin/anchors/page.tsx`

```ts
export default function PlaceholderPage() {
  return null;
}
```

**Facts:**
- Route exists and is mounted
- Page renders `null`
- No data fetching
- No policy checks
- No lifecycle gating
- No UI components

**Inventory conclusion:**
> The Anchors admin route exists **in name only**.

---

### 2.2 Components

- ❌ No anchor-specific components exist
- ❌ No reuse of generic authoring components (e.g., `FacetEditorCard`, `ExplainPanel`)

**Inventory conclusion:**
> Anchors are not modeled as frontend entities.

---

### 2.3 Data Fetching

**Backend anchor-related data sources (known to exist):**
- `/api/anchors`
- `/api/read/experiences/{experience_id}/validation`
- `/api/read/experiences/{experience_id}/authoring-policy`

**Frontend usage today:**
- ❌ No anchor data fetched on `/admin/anchors`
- ❌ No anchor entity fetching anywhere else
- ✅ Anchor *facet status* may be consumed indirectly via authoring policy

**Inventory conclusion:**
> Anchors exist in the frontend only as an **abstract facet state**, not as inspectable objects.

---

### 2.4 Forms / CRUD / Inspection

- ❌ No forms for creating or editing anchors
- ❌ No read-only views for:
  - anchor rules
  - anchor context requirements
  - anchor award proposals
  - anchor awards
  - evidence linkage

**Inventory conclusion:**
> There is **zero anchor authoring or inspection UI** today.

---

### 2.5 Policy & Capability Gates

**Canonical expectation:**
- UI affordances are driven by backend authoring policy
- Capabilities and lifecycle state gate visibility and actions

**Actual state (anchors):**
- ❌ No policy consumption
- ❌ No capability checks
- ❌ No lifecycle gating
- ❌ No explanatory UI

**Inventory conclusion:**
> The Anchors frontend does not currently participate in the policy-driven UI model.

---

## 3. What the Frontend Explicitly Does *Not* Do

These are **inventory facts**, not design critiques.

The frontend does **not** currently:

- Treat anchors as first-class entities
- Surface anchor rules or context requirements
- Display anchor award proposals or mediation
- Display anchor awards to instructors
- Provide evidence ↔ anchor traceability
- Expose framework or dimension bindings for anchors
- Support instructor explainability for anchor assertions

All of these capabilities **exist in the backend**.

---

## 4. MVP Demo Requirements — Frontend View

From `FORGERANGE_MVP_DEMO_EXPERIENCE.md`, the frontend must support:

### Instructor Needs

- Visibility that learner activity occurred
- Confirmation that evidence exists
- Time-to-completion visibility
- Ground truth vs learner submission comparison
- Explainability of system assertions

### Anchor Implications

- Anchors must be **inspectable (read-only)**
- Anchor awards must be **visible**
- Evidence linkage must be **navigable**
- Contextual assumptions (Novice, explicit instruction) must be **explicit**

---

## 5. Frontend Deltas (Strict, Justified)

Each delta is stated in the required form.

### ΔF-1: Anchor Entity Visibility

**Does not exist**  
**Required because:**  
The MVP instructor view requires inspection of *what was asserted*, not merely facet status.

---

### ΔF-2: Anchor Award Visibility

**Does not exist**  
**Required because:**  
MVP completion is defined as **evidence exists**, which is persisted as `anchor_awards`.

---

### ΔF-3: Evidence ↔ Anchor Traceability

**Does not exist**  
**Required because:**  
The MVP explicitly requires explainability and raw evidence inspection.

---

### ΔF-4: Anchor Context Transparency

**Does not exist**  
**Required because:**  
The MVP assumes a **Novice** learner with explicit instruction and low ambiguity, encoded in `anchor_context_requirements`.

---

### ΔF-5: Policy-Driven Anchor UI Participation

**Does not exist**  
**Required because:**  
ForgeRange frontend is canonically policy-driven; anchors currently bypass that model entirely.

---

## 6. Non-Deltas (Explicit)

The following are **not required** for the MVP and are therefore not deltas:

- Anchor creation or editing UI
- Automated award resolution UI
- Learner-facing anchor views
- Visualization or analytics dashboards

---

## 7. Stop Condition

- Frontend anchor inventory is complete
- All absences explicitly documented
- Deltas justified strictly against MVP needs
- No speculative features introduced
- No UI or architectural decisions made

---

**Thread Status:** Closed  
**Next Phase:** Frontend Anchors — MVP Read-Only Slice (Design & Implementation)
