# ForgeRange V2 — Authoring Spine (Canonical)

> **Status:** Locked (V2)
>
> This document captures the **canonical architectural decisions** governing ForgeRange V2 authoring, validation, and measurement.
>
> This is the **source of truth** for:
>
> * backend validation behavior
> * frontend authoring contracts
> * policy enforcement semantics
> * academic and operational defensibility

---

## 1. Core Principle

ForgeRange is **not** a scoring engine.

ForgeRange is a **domain-agnostic experiential skill engine** that:

* observes reality
* asserts claims via evidence
* exposes assumptions and confidence ceilings
* supports plural interpretation through frameworks

No black boxes.
No inferred success.
No irreversible outcomes.

---

## 2. Experience Lifecycle State Machine

Every experience exists in **exactly one** lifecycle state:

```
Draft → Measurable → Publishable → Operational → Archived
```

### State Definitions

| State       | Meaning                                              |
| ----------- | ---------------------------------------------------- |
| Draft       | Authoring intent incomplete; epistemic trust absent  |
| Measurable  | Claims are structurally valid and evidence can exist |
| Publishable | Safe for others to run and instantiate               |
| Operational | Proven stable at runtime                             |
| Archived    | Frozen, inspectable, non-mutating                    |

Lifecycle transitions are **explicit, validated, and explainable**.

---

## 3. Facet-Based Authoring Model

Authoring is **facet-based**, not linear.

Facets are order-independent; validation determines readiness.

### Facets

1. Framework Binding
2. Capability Claim
3. Dimension Declaration
4. Constraints
5. Anchors
6. Sensors
7. Targets / Instruments
8. CVE / Context

UI metaphor: **polyhedron** — facets illuminate independently.

---

## 4. Validation Philosophy

Validation is:

* read-side only
* deterministic
* explainable
* idempotent

Validation answers:

> “What is true about this experience **right now**?”

Validation **never mutates state**.

---

## 5. Facet Validation Rules (V2)

### 5.1 Frameworks — **BLOCK**

**Requirement**

* ≥ 1 framework bound via anchors

**Failure**

* Experience cannot enter **Measurable**

Frameworks are evaluated **indirectly** through anchors.

---

### 5.2 Dimensions — **BLOCK**

**Requirement**

* ≥ 1 declared dimension
* each dimension has ≥ 1 anchor

**Failure**

* Experience cannot enter **Measurable**

---

### 5.3 Anchors — **BLOCK**

**Requirement**

* each anchor has ≥ 1 deterministic rule

**Failure**

* Experience cannot enter **Measurable**

Anchors are **truth assertions**, not flags, scores, or judgments.

---

### 5.4 Sensors — **BLOCK**

**Requirement**

* each declared dimension has ≥ 1 required sensor
* each sensor declares support for that dimension

**Failure**

* Experience cannot enter **Measurable**

Sensors bound **confidence ceilings**.

---

### 5.5 Constraints — **WARN**

**Requirement**

* none (V2)

**Effect**

* Open-ended experiences are flagged but allowed

---

### 5.6 Targets / Instruments — **WARN / BLOCK**

**Requirement**

* targets must support all required sensors

**Failure**

* Experience cannot enter **Publishable**

Targets are **interchangeable instruments**, not skills.

---

### 5.7 CVE / CVSS Context — **CONDITIONAL BLOCK**

Applies only when CVEs are referenced.

**Requirement**

* CVSS v3.1 or v4.0 present

**Failure**

* Experience cannot enter **Publishable**

CVSS informs **environmental difficulty**, not learner skill.

---

## 6. Read-Side Validation Contract

### Endpoint

```
GET /api/read/experiences/{experience_id}/validation
```

### Canonical Response Shape

```json
{
  "experience_id": "uuid",
  "can_enter": {
    "measurable": true,
    "publishable": false,
    "operational": false
  },
  "blocking": [],
  "warnings": [],
  "facet_status": {
    "frameworks": "green",
    "dimensions": "green",
    "anchors": "green",
    "sensors": "green",
    "constraints": "yellow"
  },
  "computed_at": "ISO-8601"
}
```

This response is authoritative for:

* UI affordances
* CI / validation checks
* instructor inspection

---

## 7. Dimension: Speed (v1)

### Definition

**Speed** measures **time-to-anchor assertion**.

It does **not** measure:

* correctness
* stealth
* effectiveness
* skill or mastery

Only elapsed time between:

* experience start
* anchor assertion(s)

---

### Required Sensors

Examples include:

* host execution beacons
* hypervisor lifecycle hooks
* authenticated command execution

Sensors must:

* timestamp events
* declare assumptions
* expose confidence ceilings

---

### Influences

Speed may be influenced by:

* constraints
* environment
* instruction
* detection pressure

Speed is **not inherently good or bad**.

---

## 8. Framework Plurality

Multiple frameworks may interpret the same anchors differently.

ForgeRange explicitly supports:

* disagreement
* coexistence
* annotation

Frameworks:

* never override evidence
* never generate signals
* never assert success or failure

---

## 9. Transparency Requirements

Every computed or asserted value must expose:

* raw inputs
* sensors used
* assumptions
* formulas or matching rules
* confidence ceilings

Users must always be able to answer:

> “Why does the system believe this?”

---

## 10. Explicitly Out of Scope (V2)

The following are **not** part of ForgeRange V2:

* leaderboards
* points or scores
* static flags
* automatic skill awards
* adversarial multiplayer logic

These belong to **V3+**.

---

## 11. Canonical Clarification — Framework Binding

Frameworks are **not bound directly to experiences**.

Instead:

* frameworks are bound **at the anchor level**
* anchors reference frameworks via `framework_id`
* an experience satisfies the Frameworks facet **iff** ≥ 1 anchor references a framework

This enforces the principle:

> **Frameworks interpret observable truth; they do not define it.**

Frameworks therefore:

* never generate evidence
* never override sensor output
* never assert correctness or failure

---

## 12. Canonical Status

This document is:

* authoritative
* versioned
* enforceable
* test-aligned

All backend and frontend behavior **must conform**.

---

*ForgeRange V2 Authoring Spine — Locked*
