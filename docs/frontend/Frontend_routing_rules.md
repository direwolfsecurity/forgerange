# ForgeRange V2 — Frontend Routing Rules (Authoritative)

This document defines how URLs are derived from the **Next.js App Router** structure used in ForgeRange V2.

It exists to prevent a specific class of errors where valid pages return **404** due to incorrect assumptions about route groups, directory structure, or URL inference.

If routing behavior appears surprising, this document is the source of truth.

---

## 1. Route Groups `(…)`

Directories wrapped in parentheses are **route groups**.

Example:

```
app/(authed)/admin/experiences/page.tsx
```

### Properties

- Route groups are **URL-transparent**
- They do **not** appear in the browser URL
- They exist only for:
  - layout composition
  - authentication boundaries
  - code organization

### Resulting URL

```
/admin/experiences
```

`(authed)` does **not** appear in the URL.

---

## 2. Normal Directories Are URL Segments

Any directory **not** wrapped in parentheses **must appear in the URL**.

Example:

```
app/(authed)/admin/experiences/[experienceID]/authoring/page.tsx
```

Results in:

```
/admin/experiences/:experienceID/authoring
```

There is **no implicit path shortening** and no automatic domain inference.

---

## 3. There Is No Automatic “Domain Root”

Having:

```
/admin/experiences/...
```

Does **not** create:

```
/experiences/...
```

Unless you explicitly create:

```
app/(authed)/experiences/page.tsx
```

The route `/experiences` does not exist.

A request to it will correctly return **404**.

---

## 4. Authoring Is an Admin Route by Design

In ForgeRange V2:

- Experience authoring lives under `/admin`
- This enforces:
  - capability-based access
  - governance over lifecycle transitions
  - separation from player-facing views

Example:

```
/admin/experiences/:id/authoring
```

This is intentional.

Future versions may introduce:

```
/experiences/:id/play
/experiences/:id/view
```

These will be **separate routes**, not reused admin pages.

---

## 5. Debugging a 404 (Checklist)

If a page unexpectedly returns 404:

1. Locate the `page.tsx` file
2. Remove all `(…)` route groups mentally
3. Every remaining directory must appear in the URL
4. Ensure each parent directory has a `page.tsx` or `layout.tsx`

If any required segment is missing, the 404 is correct.

---

## 6. Common Mistakes to Avoid

❌ Assuming `(authed)` or other route groups appear in URLs  
❌ Assuming `/admin/foo` implies `/foo`  
❌ Navigating to shortened semantic paths that do not exist  
❌ Treating routing as domain-driven instead of directory-driven

---

## 7. One-Sentence Rule (Memorize This)

> **Only parentheses disappear from the URL. Everything else is literal.**

---

## Status

This document is:

- authoritative
- intentional
- aligned with ForgeRange V2 governance

Update only with architectural intent.

