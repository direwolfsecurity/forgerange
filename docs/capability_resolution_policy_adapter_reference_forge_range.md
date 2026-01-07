# Capability Resolution & Policy Adapter Reference (ForgeRange)

**Purpose**  
This document exists to prevent repeated integration errors between:

- the **ForgeRange capability system** (roles, scopes, resolution)
- the **Authoring Policy engine** (pure, test-locked)
- FastAPI **read-side endpoints**

If you follow this reference, you will *not* reintroduce assumptions such as `User.has_capability()` that **do not exist** in ForgeRange.

---

## 1. Ground Truth: What a `User` Is (and Is Not)

### ❌ What a User is NOT

- `User` **does not** have:
  - `has_capability()`
  - embedded permission logic
  - implicit org / event scope

The ORM model (`app/models/user.py`) is **data only**:

```python
class User(Base):
    id
    role
    org_id
    platform_roles
    team_memberships
```

All authorization decisions live **outside** the User object.

---

## 2. The Real Capability System (Authoritative)

ForgeRange uses a **two-step capability model** defined in:

```
app/core/capabilities.py
app/core/policies.py
```

### Step 1: Resolve effective capabilities

```python
caps = resolve_capabilities(
    user=user,
    org_id=org_id,
    event_id=event_id,
    team_id=team_id,
)
```

This produces a **capability set** based on:
- user role
- platform roles
- org membership
- event (experience) scope
- team membership


### Step 2: Check a capability

```python
has_capability(caps, "experience:write")  # -> bool
```

Or, if enforcement is required:

```python
assert_has_capability(
    user=user,
    capability="experience:write",
    org_id=org_id,
    event_id=event_id,
)
```

**Important:**
- `assert_has_capability` **throws** (HTTP 403)
- `has_capability` **returns a boolean**

Never confuse the two.

---

## 3. Authoring Policy Engine Contract (Locked by Tests)

The policy engine lives in:

```
app/authoring/policy.py
```

### It assumes ONLY this interface:

```python
actor.has_capability(capability: str) -> bool
```

It intentionally:
- knows nothing about FastAPI
- knows nothing about Users
- knows nothing about roles or scopes

This contract is **pytest-locked** and must not be broken.

---

## 4. The Adapter Pattern (Mandatory)

Because ForgeRange uses **capability resolution**, not user methods, we **must adapt**.

### ✅ Correct pattern: PolicyActor adapter

Used **only at the API boundary** (never inside policy code).

```python
class PolicyActor:
    def __init__(self, caps):
        self._caps = caps

    def has_capability(self, capability: str) -> bool:
        return has_capability(self._caps, capability)
```

This object:
- satisfies the policy contract
- preserves test purity
- avoids polluting the User model

---

## 5. Validation Shape Mismatch (Also Important)

### Reality
`validate_experience()` returns a **dict**:

```python
{
  "can_enter": {...},
  "blocking": [...],
  "warnings": [...],
  "facet_status": {...}
}
```

### Policy expectation

```python
validation.can_enter
validation.blocking
validation.warnings
validation.facet_status
```

### Required adaptation (one-time, explicit)

```python
from types import SimpleNamespace

validation = SimpleNamespace(
    can_enter=v["can_enter"],
    blocking=v["blocking"],
    warnings=v["warnings"],
    facet_status=v["facet_status"],
)
```

Do **not** change the validation engine to satisfy policy.

---

## 6. Canonical Read-Side Pattern (Authoring Policy)

All read-side authoring policy endpoints **must** follow this sequence:

1. Load `Experience`
2. Run `validate_experience()`
3. Adapt validation dict → object
4. Resolve capabilities
5. Wrap capabilities in `PolicyActor`
6. Call `compute_authoring_policy()`
7. Return result

No shortcuts.

---

## 7. Anti-Patterns (Do NOT Do These)

❌ Adding `has_capability` to `User`  
❌ Calling `assert_has_capability` inside policy code  
❌ Letting UI infer permissions  
❌ Duplicating lifecycle logic in routes or frontend  
❌ Passing raw `User` objects into policy engines

These all reintroduce coupling and break governance guarantees.

---

## 8. Why This Matters (ForgeRange-Specific)

ForgeRange policy is designed to be:

- **Explainable** (every disabled action has reasons)
- **Test-locked** (pytest enforces governance)
- **UI-driven by policy, not inference**
- **Future-proof** for new capability scopes

The adapter boundary is what makes this possible.

---

## 9. One-Sentence Rule (Memorize This)

> **Users do not have capabilities. Contexts do.**

Whenever policy needs permissions:
- resolve capabilities
- adapt
- never assume

---

## Status

✔ Authoring Policy endpoint operational  
✔ Capability integration corrected  
✔ Reference documented to prevent regression

You may now safely proceed to **Step 4: Experience Authoring UI**.

