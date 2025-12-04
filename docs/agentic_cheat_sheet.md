# 🐺 ForgeRange Agentic Harness v1 — Cheat Sheet

This document explains the **exact workflow** for safely performing large, agentic code changes in ForgeRange V2.

Use this every time you:
- refactor backend or frontend modules
- update API routes
- align schemas & types
- rebuild UI pages or dialogs
- perform multi-file agentic edits

The harness ensures **no drift, no corruption, no broken imports, and no mismatched API routes**.

---

# 🎯 Goals
- Keep backend, frontend, and API spec perfectly aligned.
- Catch errors immediately via automated assertions.
- Provide a safe, reversible workflow for agentic code manipulation.
- Move fast without breaking the system.

---

# 🧩 Your Workflow (Tim)
Follow these four steps for every significant change.

## **1. (Optional) Capture a pre-change snapshot**
This records the current state of all relevant files.

```bash
python scripts/snapshot.py
```

Snapshots are stored in the `snapshots/` directory.

---

## **2. Run the full harness (backend + frontend checks)**
Before any agentic edits:

```bash
./scripts/check_all.sh
```

If it passes → you are starting from a **good, consistent state**.
If it fails → tell ChatGPT the error and we fix it first.

---

## **3. Request an agentic change**
Examples:
- "Refactor users CRUD to match the new API spec."
- "Add a new endpoint for anchors."
- "Rewrite the team admin page."
- "Fix this error shown in the harness."

You can:
- paste a file
- paste a folder
- tell ChatGPT the path and desired behavior

ChatGPT then produces **safe, deterministic, copy‑paste‑ready code**, grounded in:
- the API spec
- your filesystem
- your architecture
- your naming conventions

This is the **agentic magic**.

---

## **4. Apply changes → Run harness again**
After updating files, run:

```bash
./scripts/check_all.sh
```

### If it passes:
🎉 Done. The changes are safe.

### If it fails:
❌ Tell ChatGPT the error message.
We fix it, re-apply, and run again.

Repeat until you get:

```
All checks passed.
```

---

# 🧪 Behind the Scenes (What ChatGPT Does)
During each agentic request, ChatGPT:

### Loads:
- your API spec
- directory structure
- your exact code
- component & module dependencies
- backend & frontend architecture

### Enforces:
- correct API paths
- correct models & schemas
- no drift from spec
- no broken imports
- no mismatched TypeScript types
- no outdated code patterns

### Outputs:
- full updated files
- safe diffs
- correct imports
- error‑free modules

Everything stays aligned.

---

# 🧰 Tools Included

## **scripts/snapshot.py**
Creates a hash-based snapshot of all project files.

## **scripts/assert_backend.py**
- loads FastAPI
- verifies routes
- validates OpenAPI generation
- checks API spec vs actual routes

## **scripts/assert_frontend.mjs**
Runs:
- ESLint
- TypeScript type-checks

## **scripts/check_all.sh**
Convenience wrapper:
- backend assertions
- frontend assertions

---

# 🏁 TL;DR — The Entire Workflow

1. **(Optional)** `python scripts/snapshot.py`
2. **Run checks** → `./scripts/check_all.sh`
3. **Request changes from ChatGPT**
4. **Apply changes**
5. **Run checks again** → `./scripts/check_all.sh`
6. Repeat as needed

You now have a **fast, safe, agentic development pipeline** for ForgeRange V2.

---

# Ready for use
This file lives in the repo for reference during every major change.

🐺 **ForgeRange Strong.**

