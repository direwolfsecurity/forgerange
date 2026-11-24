# ForgeRange V2 — Feature Inventory Block: Anchors (Reconciled)

> **Status:** Inventory Complete · Backend-Reconciled
>
> This document reconciles the Anchors Feature Inventory with **actual backend persistence**, validation policy, and MVP constraints.
>
> Scope is strictly **inventory and delta identification**. No design, no new features, no implementation decisions.

---

## 1. Backend Inventory — Anchors (Authoritative)

The Anchors domain is **fully implemented and persisted** in the backend. The following tables exist and define the complete anchor lifecycle.

### 1.1 Persisted Tables

| Table | Purpose |
|------|--------|
| `anchors` | Defines experience-scoped observable truth assertions |
| `anchor_rules` | Declarative, deterministic evidence-matching rules |
| `anchor_context_requirements` | Contextual validity constraints (skill + Dreyfus + conditions) |
| `anchor_award_proposals` | Evidence-driven candidate assertions requiring resolution |
| `anchor_awards` | Timestamped, participant-scoped anchor assertions |

---

### 1.2 Anchors

**Table:** `anchors`

**Facts:**
- Anchors are first-class, persisted entities
- Scoped to an experience (`experience_id`)
- Identified by a stable, author-defined `key`
- May reference:
  - a framework (`framework_id`, optional)
  - a dimension (`dimension_key`, optional)
- Support enable/disable without deletion
- Carry declarative `assertion_semantics` (jsonb)

Anchors are the **sole mechanism** by which:
- evidence becomes interpretable
- frameworks contextualize reality
- dimensions bind to observable events

Anchors are **not flags, scores, or judgments**.

---

### 1.3 Anchor Rules

**Table:** `anchor_rules`

**Facts:**
- Rules are persisted, anchor-scoped entities
- Each anchor must have ≥ 1 rule to be valid
- Rules declaratively match evidence using:
  - verb IRI
  - object IRI prefix
- Rules may optionally bind to a target instance
- Rules are deterministic and stateless

Rules define **what qualifies as evidence**, not correctness or success.

---

### 1.4 Anchor Context Requirements

**Table:** `anchor_context_requirements`

**Facts:**
- Anchor applicability is explicitly constrained by:
  - skill
  - Dreyfus level (enforced enum: novice → expert); credit needs a session played at that
    level or higher (recorded on the session; see `design/difficulty_and_perspective.md`)
- Context requirements are immutable authored facts
- Applicability is declared, not inferred

This mechanism encodes **learning conditions**, not outcomes.

---

### 1.5 Anchor Award Proposals

**Table:** `anchor_award_proposals`

**Facts:**
- Proposals are always evidence-driven
- Evidence may map to multiple candidate anchors
- Resolution is explicit and persisted
- Proposals may resolve to:
  - a specific anchor
  - rejection
  - no resolution

This preserves epistemic uncertainty and mediation.

---

### 1.6 Anchor Awards

**Table:** `anchor_awards`

**Facts:**
- Anchor awards are persisted assertions of fact
- Scoped per (anchor × participant)
- Idempotent per participant
- Timestamped (`awarded_at`)
- May reference evidence
- Preserve contextual state at assertion time

Anchor awards represent **facts**, not scores.

---

## 2. Policy & Validation Reconciliation

Anchors align exactly with the **Authoring Spine** and **Authoring Policy**.

### Lifecycle Gating

- Anchors are an **epistemic blocker** for entry into **Measurable**
- Requirement: each anchor has ≥ 1 deterministic rule
- Missing or invalid anchors prevent measurability

### Framework Binding

- Frameworks are bound **at the anchor level**, not the experience level
- An experience satisfies the Frameworks facet iff ≥ 1 anchor references a framework

### Determinism & Explainability

- All anchor assertions are explainable via:
  - rules
  - context requirements
  - evidence records
  - explicit resolution

No inference or black-box logic exists in the anchor system.

---

## 3. MVP Demo Alignment (Strict)

From `FORGERANGE_MVP_DEMO_EXPERIENCE.md`:

### MVP Requirements

- Learner completes task when evidence exists
- No correctness judgment
- Instructor can inspect evidence and timing
- Default learner level: **Novice**

### Anchor Mapping

| MVP Need | Backend Mechanism |
|--------|------------------|
| Observable learner action | `anchor_rules` |
| Evidence capture | `evidence_records` + proposals |
| Completion without scoring | `anchor_awards` |
| Time-to-completion | `anchor_awards.awarded_at` |
| Novice assumptions | `anchor_context_requirements` |

The MVP requires **no new anchor features**.

---

## 4. Delta Identification

All backend anchor requirements for the MVP **already exist**.

### Backend Deltas

- **None** for MVP anchor functionality

### Frontend Deltas (Identified, Not Designed)

The frontend currently:
- Treats anchors primarily as a facet status
- Does not surface:
  - anchor rules
  - context requirements
  - award proposals
  - award evidence linkage

These are **visibility and affordance gaps**, not backend capability gaps.

---

## 5. Stop Condition

- Backend Anchors inventory is complete and reconciled
- Policy alignment confirmed
- MVP anchor requirements fully satisfied
- No speculative features introduced

**Next Step:** Frontend Anchors Inventory

