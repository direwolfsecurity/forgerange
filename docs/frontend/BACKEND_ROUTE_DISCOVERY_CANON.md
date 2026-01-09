# ForgeRange Backend – Route Discovery Canon

**Status:** Canonical  
**Scope:** Backend + Frontend integration  

This document defines how we determine what backend routes exist.

---

## Rule #1: Never Assume Routes Exist

Routes must be discovered, not guessed.

---

## Method A: OpenAPI (Source of Truth)

GET /openapi.json

Use this to:
- Confirm path names
- Confirm HTTP methods
- Confirm parameter names
- Confirm response schemas

---

## Method B: Runtime Route Dump

```python
from app.main import app

for r in app.routes:
    try:
        methods = ",".join(sorted(r.methods))
        print(f"{methods:10} {r.path}")
    except Exception:
        pass
```

This confirms what FastAPI actually mounted.

---

## Example (Authoring Policy)

Canonical route:

GET /api/read/experiences/{experience_id}/authoring-policy

If frontend gets 404:
- Check spelling
- Check hyphen vs underscore
- Check param name
- Check prefix (/api/read)

---

## Golden Rule

Frontend routes MUST be backed by:
1. OpenAPI entry
2. Runtime route presence

If either is missing → stop and fix backend first.
