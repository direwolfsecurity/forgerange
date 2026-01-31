# ForgeRange V2 — Feature Inventory Block: Frameworks

**Status:** Complete  
**Phase:** 0.5 → Feature Inventory  
**Scope:** Inventory + Delta Identification Only  
**Constraints:** No new features designed, no code written, no future phases referenced.

This document records the **final, authoritative inventory** of the Frameworks domain in ForgeRange V2 and identifies the **explicit deltas** required to satisfy the ForgeRange MVP Demo Experience.

---

## 1. Backend Inventory — Frameworks

### 1.1 Tables

**Table:** `forgerange.frameworks`

Frameworks are a **first-class persisted domain**.

Columns:
- `id` (uuid, primary key)
- `key` (text, unique, stable identifier)
- `name` (text)
- `type` (text, constrained)
- `version` (text, nullable)
- `source_uri` (text, nullable)
- `metadata_json` (jsonb, default `{}`)
- `created_at` (timestamp with time zone)

Indexes:
- `frameworks_pkey`
- `frameworks_key_key` (unique)

Check constraint:
```
frameworks.type ∈ { mitre, pps, research, fictional, custom }
```

---

### 1.2 Models / Schemas

- Database model exists.
- No standalone public API schema (`FrameworkOut`, etc.) is declared.
- Frameworks are not represented as a top-level Experience field.

Framework references exist **only via anchors**.

---

### 1.3 Enums / Type Constraints

- No Python enum is declared.
- A **database-level constraint** enforces allowed framework types.

This constraint is authoritative.

---

### 1.4 Relationships

**Anchor → Framework (many-to-one)**

```
anchors.framework_id → frameworks.id
ON DELETE SET NULL
```

Key properties:
- Anchors may reference one framework.
- Frameworks are **not bound directly to experiences**.
- Experience-level framework presence is evaluated indirectly via anchors.

---

### 1.5 Routes

- No `/api/frameworks` CRUD routes are declared.
- No standalone framework read endpoints exist.
- Frameworks surface indirectly through:
  - anchor payloads
  - validation responses
  - authoring policy responses

This is the current canonical API surface.

---

## 2. Frontend Inventory — Frameworks

### 2.1 Pages

- No framework-specific pages exist.
- No framework authoring or management routes exist.

---

### 2.2 Components

- No framework-specific components exist.
- Frameworks appear only as a **facet status** within generic authoring UI components.

---

### 2.3 Forms

- No forms exist for selecting, editing, or binding frameworks.
- No direct user input is captured for frameworks.

---

### 2.4 Data Fetches

Framework-related data is retrieved **indirectly** via:

- `GET /api/read/experiences/{id}/validation`
- `GET /api/read/experiences/{id}/authoring-policy`

There are no direct framework fetches.

---

### 2.5 Policy Gates

Frameworks are an **epistemic blocker**.

- If no anchor references a framework:
  - The experience cannot enter the `Measurable` lifecycle state.
- Enforcement is backend-authoritative.
- Frontend renders policy decisions; it does not infer them.

---

## 3. Policies Governing Frameworks

### 3.1 Authoring Policy

- Frameworks interpret anchors.
- Frameworks do not generate evidence.
- Frameworks do not override sensors or outcomes.
- Framework presence is required for measurability.

---

### 3.2 Visibility Rules

- Framework presence is visible via validation and policy outputs.
- Framework metadata is not directly visible unless surfaced indirectly.

---

### 3.3 Mutability Constraints

- No implicit mutation of frameworks exists.
- Framework binding occurs only through anchor configuration.
- No lifecycle state allows inferred or automatic framework changes.

---

## 4. ForgeRange MVP Demo Requirements (Frameworks)

Derived strictly from `FORGERANGE_MVP_DEMO_EXPERIENCE.md`.

The MVP demo requires:

1. At least one framework bound to the experience.
2. MITRE ATT&CK as the interpretive framework.
3. Framework presence prior to entering `Measurable`.
4. Instructor explainability of framework context.

The MVP demo explicitly does **not** require:
- Framework authoring UI
- Multiple framework comparison
- Framework version selection UI
- Analytics or scoring tied to frameworks

---

## 5. Delta Identification (Explicit and Justified)

### Δ1 — Frameworks Domain Is Not Documented in the API Spec

**Statement**  
The `frameworks` domain exists in the database but was previously undocumented in the Backend API Specification.

**Justification**  
The MVP demo requires MITRE ATT&CK to be a known, explainable interpretive framework.

**Status**  
Resolved via API spec update.

---

### Δ2 — Anchor → Framework Relationship Was Implicit

**Statement**  
The anchor-level framework binding existed in the database but was not explicitly documented.

**Justification**  
Framework presence is evaluated via anchors, which determines whether an experience can enter `Measurable`.

**Status**  
Resolved via API spec and Authoring Spine clarification.

---

### Δ3 — Framework Presence Was Not Explicitly Explained to the UI Layer

**Statement**  
Framework binding affects validation but was not explicitly described as anchor-mediated.

**Justification**  
The MVP demo requires instructor-facing explainability of how evidence is interpreted.

**Status**  
Resolved via documentation; no API surface changes required.

---

## 6. Stop Condition Confirmation

- Backend inventory complete
- Frontend inventory complete
- Policies explicitly documented
- MVP requirements satisfied
- Deltas identified and resolved at the documentation level
- No implementation decisions made

---

**Frameworks Feature Inventory is complete and closed.**
