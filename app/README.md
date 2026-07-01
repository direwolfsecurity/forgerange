# ForgeRange Developer Guide

This guide defines the **canonical development specification** for
ForgeRange backend + frontend CRUD modules.\
It ensures every new module (Events, Anchors, Targets, Proxmox, etc.) is
consistent, fast to build, and low-error.

------------------------------------------------------------------------

## 1. Repository Layout

### 1.1 Backend (FastAPI)

    app/
     ├── main.py
     ├── db.py
     ├── core/security.py
     ├── models/            # one file per entity (see app/models/__init__.py)
     ├── schemas/
     └── routes/

### 1.2 Frontend (Next.js / App Router)

    frontend/app/
     ├── login/
     ├── dashboard/
     ├── admin/
     │    ├── users/
     │    ├── teams/
     │    ├── events/
     │    ├── anchors/
     │    └── targets/
     └── api/
          ├── auth/
          ├── users/
          ├── teams/
          ├── events/
          ├── anchors/
          └── targets/

------------------------------------------------------------------------

## 2. Backend Patterns (FastAPI)

### 2.1 Models

SQLAlchemy models are one file per entity under `app/models/`, each imported in
`app/models/__init__.py` (import order matters so relationships resolve).

-   SQLAlchemy 2.0 style
-   UUID primary keys
-   All tables use `schema="forgerange"`\
-   Relationships use `lazy="selectin"` or `lazy="joined"`

### Example (Team + User excerpt)

``` python
class Team(Base):
    __tablename__ = "teams"
    __table_args__ = {"schema": "forgerange"}
    ...
```

``` python
class User(Base):
    __tablename__ = "users"
    __table_args__ = {"schema": "forgerange"}
    ...
```

------------------------------------------------------------------------

### 2.2 Schemas (Pydantic)

Each module gets:

-   `<Entity>Base`
-   `<Entity>Create`
-   `<Entity>Update`
-   `<Entity>Out`

And:

``` python
class Config:
    from_attributes = True
```

------------------------------------------------------------------------

### 2.3 Routes (CRUD)

-   Each module has `app/routes/<entity>.py`
-   All admin routes require `get_current_admin`
-   CRUD endpoints:
    -   GET /
    -   POST /
    -   GET /`<id>`{=html}
    -   PUT /`<id>`{=html}
    -   DELETE /`<id>`{=html}

Routers must be added to:

    main.py

Example:

``` python
app.include_router(teams.router, prefix="/api/teams", tags=["Teams"])
```

------------------------------------------------------------------------

## 3. Frontend Patterns (Next.js)

### 3.1 Backend URL

    NEXT_PUBLIC_BACKEND_URL=http://<backend-ip>:8000

Never hardcode backend URLs in components.

------------------------------------------------------------------------

### 3.2 Proxy Routes

Every module has:

    app/api/<entity>/route.ts
    app/api/<entity>/[id]/route.ts

Rules:

-   Always await `cookies()`
-   Always forward `Cookie: session=<value>`
-   Dynamic routes require:

``` ts
context: { params: Promise<{ id: string }> }
```

------------------------------------------------------------------------

### 3.3 Admin Pages

Each module has:

-   `/admin/<entity>/page.tsx` (list)
-   `/admin/<entity>/new/page.tsx` (create)
-   `/admin/<entity>/<id>/edit/page.tsx` (edit/delete)

Admin pages are **client components**:

``` ts
"use client";
```

------------------------------------------------------------------------

## 4. Adding a New CRUD Module (Checklist)

### Backend

-   Migration\
-   Model\
-   Schemas\
-   Router\
-   Add router to `main.py`

### Frontend

-   `/api/<entity>` proxy\
-   `/api/<id>` proxy\
-   Admin list page\
-   Admin create page\
-   Admin edit page\
-   Sidebar link

### Test

-   Create\
-   List\
-   Edit\
-   Delete\
-   Verify backend logs

------------------------------------------------------------------------

## B. CRUD Boilerplate Template (Generic "Thing" Example)

A complete backend + frontend template using a placeholder entity
`Thing` is included for developers. Replace:

-   `Thing` → actual model name
-   `things` → plural route name
-   Fields → real schema fields

This template contains:

-   Model
-   Schemas
-   Routes
-   Proxy routes
-   Admin pages

------------------------------------------------------------------------

*End of README*
