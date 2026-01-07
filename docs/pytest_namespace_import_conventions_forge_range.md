# Pytest Namespace & Import Conventions (ForgeRange)

This document captures the **canonical pytest structure and import rules** for the ForgeRange repository.

It exists to prevent a repeat of the namespace / import issues encountered during the **Authoring Policy** test rollout.

If you follow this exactly, pytest will remain boring and predictable.

---

## Executive Summary (TL;DR)

**Do this and you will not hit namespace problems:**

1. `pytest.ini` owns `PYTHONPATH` (do not fight it)
2. `conftest.py` defines **fixtures only**
3. Helper functions are **explicitly imported** from helper modules
4. Test directories that use relative imports **must be packages**
5. Never rely on implicit globals or `sys.path` hacks

---

## 1. Canonical Repo Assumptions

ForgeRange is structured as a **flat application package**, not a nested `app/app` layout.

```
/opt/forgerange/app
├── authoring/
├── validation/
├── routes/
├── tests/
│   ├── validation/
│   └── authoring_policy/
├── pytest.ini
└── __init__.py
```

Key point:
- The **repo root** (`/opt/forgerange/app`) is the Python import root
- Subdirectories are imported directly (`authoring.policy`, `validation.engine`, etc.)

---

## 2. pytest.ini Is the Authority

ForgeRange uses this configuration:

```ini
[pytest]
pythonpath = .
```

This means:
- `/opt/forgerange/app` is automatically added to `sys.path`
- **Do not** manually insert paths in tests
- **Do not** try to import via fake package names (e.g. `from app...`)

If pytest imports work elsewhere in the repo, **copy that pattern exactly**.

---

## 3. What `conftest.py` Is (and Is Not)

### `conftest.py` **IS** for:
- pytest fixtures (`@pytest.fixture`)
- test configuration

### `conftest.py` **IS NOT** for:
- sharing normal functions
- injecting global symbols
- fixing import paths

> pytest only auto-injects **fixtures**, nothing else.

### Correct `conftest.py` example

```python
import pytest
from types import SimpleNamespace

@pytest.fixture
def actor_with_write():
    return SimpleNamespace(has_capability=lambda cap: cap == "experience:write")

@pytest.fixture
def actor_read_only():
    return SimpleNamespace(has_capability=lambda cap: False)
```

---

## 4. Helper Functions: The Correct Pattern

If tests need helper functions (factories, builders, stubs):

### Create a helpers module

```
tests/authoring_policy/helpers.py
```

```python
from types import SimpleNamespace

def experience(state):
    return SimpleNamespace(lifecycle_state=state)

def validation(*, can_measurable=True, can_publishable=True, can_operational=True,
               blockers=None, warnings=None, facet_status=None):
    return SimpleNamespace(
        can_enter={
            "measurable": can_measurable,
            "publishable": can_publishable,
            "operational": can_operational,
        },
        blocking=blockers or [],
        warnings=warnings or [],
        facet_status=facet_status or {},
    )
```

### Import helpers explicitly in test files

```python
from authoring.policy import compute_authoring_policy
from .helpers import experience, validation
```

There is **no magic sharing** of these names.

---

## 5. Test Directories Using Relative Imports Must Be Packages

If you use:

```python
from .helpers import experience
```

Then the directory **must** contain `__init__.py`.

### Required files

```bash
touch tests/__init__.py
touch tests/authoring_policy/__init__.py
```

Without these, pytest will error with:

```
ImportError: attempted relative import with no known parent package
```

---

## 6. Absolute vs Relative Imports (Rule of Thumb)

| Situation | Use |
|---------|-----|
| Importing app code | Absolute (`authoring.policy`) |
| Importing test helpers | Relative (`.helpers`) |
| Sharing fixtures | `conftest.py` |

Never mix these responsibilities.

---

## 7. Anti-Patterns (Do NOT Do These)

❌ Adding `sys.path` manipulation to tests
❌ Importing helpers via `conftest.py`
❌ Relying on implicit globals
❌ Mixing fixtures and helpers in the same file
❌ Using fake package names (`from app...`)

These cause exactly the whack-a-mole behavior we just eliminated.

---

## 8. When Adding New Test Suites

Use this checklist:

- [ ] Directory has `__init__.py`
- [ ] `conftest.py` contains **fixtures only**
- [ ] Helpers live in `helpers.py`
- [ ] Helpers are imported explicitly
- [ ] App code imports match existing working tests

If all boxes are checked, pytest will stay green.

---

## 9. Why This Matters (ForgeRange-Specific)

ForgeRange relies on **governance enforced by tests**:

- Lifecycle rules
- Policy semantics
- Validation contracts

Unstable test imports undermine governance guarantees.

This structure ensures:
- Deterministic test execution
- Clear ownership of symbols
- Future contributors do not accidentally weaken constraints

---

**If in doubt: copy an existing working test suite and modify it minimally.**

That rule alone avoids 90% of pytest problems.

