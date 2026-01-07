# ForgeRange Authoring Contract

## Purpose

The ForgeRange Authoring Contract defines the **canonical, executable rules** that govern how an experience progresses from draft to runtime.

This contract:
- Is enforced by code, not policy documents
- Is validated by golden pytest cases
- Drives backend validation, frontend affordances, and operational governance
- Separates *epistemic validity* from *deployability* and *runtime safety*

If this contract changes, tests must change first.

---

## Core Principle

> **An experience is not a binary artifact. It progresses through explicit lifecycle states.**

Each state has:
- Required facets
- Blocking conditions
- Non‑blocking quality warnings
- Explicit operational meaning

---

## Lifecycle States

### 1. Draft

**Definition:** Authoring intent is incomplete.

**Characteristics:**
- One or more epistemic blockers present
- No meaningful evaluation possible

**Typical blockers:**
- `frameworks`
- `dimensions`
- `anchors`
- `sensors`

---

### 2. Measurable

**Definition:** The experience can generate interpretable evidence.

**Gate condition:**

```
No epistemic blockers present
```

**Epistemic blockers:**
- frameworks
- dimensions
- anchors
- sensors

**Meaning:**
- Evidence can exist
- Behavior can be observed
- Results may not yet be deployable

---

### 3. Publishable

**Definition:** The experience can be deployed to learners or operators.

**Gate condition:**

```
Measurable AND no publishability blockers AND no warnings
```

**Publishability blockers:**
- targets

**Meaning:**
- Scope is defined
- Constraints are explicit
- Experience can be instantiated safely

---

### 4. Operational

**Definition:** The experience can be safely run repeatedly in production.

**Gate condition:**

```
Publishable AND no operational blockers
```

**Operational blockers:**
- reset_policy

**Meaning:**
- State contamination is controlled
- Infrastructure safety is preserved
- Re‑runs are deterministic or explicitly persistent

---

## Facet Semantics

| Facet | Role |
|------|------|
| frameworks | Interpretation model |
| dimensions | Measurement intent |
| anchors | Observable events |
| sensors | Signal generation |
| constraints | Contextual validity |
| targets | Deployment scope |
| reset_policy | Runtime safety |

Each facet belongs to **exactly one lifecycle gate**.

---

## Blocking vs Warning

### Blocking
- Prevents lifecycle progression
- Explicitly stops entry into a state

### Warning
- Indicates quality or rigor issues
- Does **not** block measurability
- **Does** block publishability

---

## Contract Guarantees

- Validation is deterministic
- Lifecycle transitions are explainable
- Frontend UI can be derived directly from this contract
- Governance is enforced, not documented

---

## Change Policy

Any change to lifecycle semantics MUST:
1. Introduce or modify a golden pytest case
2. Fail before code changes
3. Pass after minimal engine modification

There are no silent contract changes.

