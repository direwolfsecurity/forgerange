# Frontend restart — plan and static-export evaluation

Status: **approved 2026-11-16; starts after Phase 0i.** Decisions are recorded
at the end and override the text above where they differ.

Builds on `docs/frontend_audit_2026-11.md` and the decisions locked in
`docs/cleanup_and_db_adoption_brief.md` (2026-11-16): restart the structure
and port the working parts; green means territory held; hex is for teams and
territory; `ActRail` is the five narrative acts and lifecycle phases get a
plain stepper.

Two parts: the evaluation of a static export (report, with a recommendation),
then the restart plan itself. The plan is written so that the framework
decision changes only its first and last steps.

---

# Part 1 — Static export (`output: 'export'`) evaluation

## What it would change

Today production runs a Node process (`next start`, port 3000, user
`www-data`). With `output: 'export'`, `next build` writes plain HTML, JS and
CSS to `out/`, and any web server (nginx, or FastAPI's own static mount)
serves it. There is no Node process in production.

## What the app uses from the Next server today

Measured on `main`:

| Server feature | Used? | Where |
|---|---|---|
| Server-side data fetching, server actions, route handlers | No | No `route.ts`, no `"use server"`, no server-side `fetch` |
| `next/headers`, `cookies()` | No | — |
| `next/image` optimisation | Once | `app/login/page.tsx` |
| Middleware | Yes | `middleware.ts`: redirect to `/login` when the `session` cookie is absent, for `/admin`, `/events`, `/targets`, `/sensors` |
| Rewrites | Yes | `next.config.ts`: `/uploads/*` → backend |
| Dynamic route segments | Yes | 11 pages under 7 `[param]` folders |
| Server-component pages reading `params` | Yes, 2 | `admin/experiences/[experienceID]/page.tsx`, `…/participants/[participantID]/anchors/page.tsx` |
| Server-rendered HTML | In name only | 20 of 32 page/layout files are client components; the 12 server ones are layouts, six `null` stubs and two thin wrappers. All data is fetched in the browser. |

So the app is a client-side application that happens to be served by a Node
server. That is the case for removing the server.

## What breaks, and the workaround

| Breaks | Workaround | Cost |
|---|---|---|
| **Middleware does not run.** | Not needed for security: it only checks that a cookie exists, the backend authorises every call, and the `(authed)` layout already redirects on a 401 (that is how `/sessions` and `/` are protected today). Delete it and keep the layout redirect. The one visible difference is a brief loading state before the redirect instead of an immediate one. | Small |
| **Rewrites do not run.** | The `/uploads` proxy moves to whatever serves the static files (one nginx `location`), or the frontend uses the absolute backend URL for uploads. No component references `/uploads` today, so it may simply be dead. | Small |
| **Dynamic routes need every parameter value at build time** (`generateStaticParams`). IDs are database UUIDs, so they cannot be listed. This is the real obstacle. | Three options, below. | Medium to large |
| `useSearchParams` needs a `<Suspense>` boundary (`sessions/play`). | Add the boundary. | Trivial |
| `next/image` optimisation (one image on the login page). | Plain `<img>`, or `images.unoptimized`. | Trivial |
| The two server-component pages that read `params`. | Become client components using `useParams`, like the other nine. | Small |
| The WebSocket console. | Unaffected: the browser already connects straight to the backend. | None |

### The dynamic-route problem

Eleven pages have URLs like `/events/<uuid>`. A static export has no server to
answer for a path it did not pre-build. Options:

- **A. Query-string URLs.** `/events/detail?id=<uuid>`. Works with plain
  static hosting. Every dynamic page and every link to it changes; URLs get
  uglier; nested cases (`experience` + `anchor`) carry two parameters.
- **B. Placeholder page plus a server fallback.** Pre-build each dynamic
  route once with a dummy parameter and have nginx serve that file for any
  matching path; the page reads the real ID from the URL in the browser.
  Keeps today's URLs. It depends on undocumented behaviour (the client router
  reconciling a placeholder param with the real URL) and on one nginx rule
  per route. It can break on a Next upgrade with no warning.
- **C. Leave Next for a client-side router** (Vite with React Router or
  TanStack Router). Dynamic routes are native, the build is a static bundle,
  and a single fallback rule (`try_files … /index.html`) covers every route.
  Pages, components, the API client, Tailwind v4 and shadcn port unchanged;
  what changes is the routing layer: `app/` file conventions, `next/link`,
  `next/navigation`, `next/font`. 28 files import from `next/*` (19 use
  `next/navigation`, 8 `next/link`).

## "One build, many sites"

`NEXT_PUBLIC_*` values are compiled into the JavaScript. With the current
setup each site (dev host, classroom, production) must run its own build with
its own backend URL. Under a static build the alternative is a small
`config.json` served next to the app and fetched at startup, holding the
backend URL: one build artefact deploys everywhere and the site-specific part
is a file an operator edits. This works for options A, B and C alike. It also
works with `next start`, but there the Node server already makes per-site
builds cheap, so the gain is smaller.

A related simplification becomes available: if nginx serves the static app
and proxies `/api` and `/uploads` to the backend on the **same origin**, the
frontend needs no backend URL at all, CORS configuration disappears, and the
session cookie stops depending on cross-origin rules.

## Cost and benefit

| | Stay on `next start` | Static export on Next (A or B) | Vite SPA (C) |
|---|---|---|---|
| Node server in production | Yes | No | No |
| Exposure to Next server advisories (the 16.0.3 RCE class) | Yes; needs prompt patching | No | No |
| Dynamic routes | Work | Awkward (A) or fragile (B) | Work |
| One build for all sites | No (possible with extra work) | Yes | Yes |
| Port effort for kept code | None | Small to medium | Medium: routing layer and 28 files that import `next/*` |
| Frameworks features given up | None | Middleware, rewrites, server components | Same, plus Next conventions |
| Fits the "build is a deploy" problem | No; still builds into the served directory unless 0d fixes it | Yes; `out/` is copied to a release directory | Yes |

## Recommendation

**Go static, and do it by leaving Next (option C), as the first step of the
restart rather than a separate migration.**

Reasons:

1. The app uses nothing from the Next server that it needs. The server's
   contribution today is a cookie-presence redirect, one proxy rule and a
   critical advisory.
2. Static export *on Next* is the worst of both: the framework is kept, but
   its routing has to be fought (A) or tricked (B) on every dynamic page.
3. The restart already rebuilds the shell, navigation and route tree. That is
   exactly the part option C replaces. Doing both at once does not double the
   risk the way the audit feared, because the routing layer is being rewritten
   anyway; what the audit wanted to protect — pages, wrappers, authoring
   adapters, sessions views — ports unchanged in either case.
4. It settles deployment: a release is a folder of static files plus a
   `config.json`, served by nginx, which also solves same-origin and removes
   CORS.

This reverses the audit's lean ("stay on Next, patched, for this restart").
What changed is the list of facts: the per-site build constraint, the
classroom deployment requirement, and the measurement above that the only
server features in use are a cookie-presence redirect, one proxy rule and
one optimised image.

The honest counter-argument: staying on Next costs nothing now and keeps
server rendering available if a public, unauthenticated page (a spectator
scoreboard, say) ever needs fast first paint or link previews. If that is on
the roadmap, stay on Next and accept the Node process. A static SPA can still
serve a public scoreboard; it just renders after load.

**If you prefer to stay on Next:** keep `next start`, finish 0d (release
directories) so a build stops being a deploy, and keep Next patched. Nothing
else in Part 2 changes.

---

# Part 2 — Restart plan

## Before anything else

**Phase 0c is not actually done.** The brief records the Next 16.4.6 bump as
"deploy approved, run by the user", but on `main` `frontend/package.json` and
the installed `node_modules` are still 16.0.3, and the live build is still
dated 2026-07-04. The patched copy exists only in a scratch directory. The
live frontend is therefore still exposed to GHSA-9qr9-h5gf-34mp, and
`/sessions/*` is still a 404 in production. This should be closed whichever
way Part 1 is decided, because the restart will take weeks and the current
frontend keeps serving meanwhile.

## Principles

1. Old and new coexist until the last module is ported; each port deletes
   the old route in the same change.
2. Nothing is rewritten that the audit marked "keep".
3. Backend-authoritative: types are generated from `/openapi.json`,
   capabilities come from `/api/me/capabilities`, per-resource permissions
   come from a policy object in the response.
4. One design system. No new `fr-*` usage; the neon pack is deleted, not
   migrated.
5. Every step ends with `npm run check:frontend`, a build in an isolated
   copy, and a logged-in walkthrough of the pages it touched.

## Target layout

As proposed in the audit, unchanged:

```
frontend/
  app/ or src/routes/     routes only: thin pages that compose features
  features/
    exercise/  labs/  authoring/  admin/      (economy/ later)
      api/ components/ hooks/
  platform/
    api/        client, generated types
    auth/       me, capabilities, policy helpers
    realtime/   one subscription layer
    design/     tokens, primitives
    viz/        map, scoreboard, twin (lazy-loaded)
```

A feature imports from `platform/`, never from another feature. An ESLint
boundary rule enforces it.

## Steps

Sizes are relative (S/M/L), not estimates of days.

| # | Step | Size | Depends on |
|---|---|---|---|
| R0 | **Foundation.** New shell (top bar, navigation, footer status line per the mockup), route skeleton, `platform/` folders, boundary lint rule. Under option C this is where the Vite app is created beside the Next one. Runtime `config.json` loader. | M | Framework decision |
| R1 | **Design system.** Promote `comp-*` to the single token set; add the missing `--raise` and `--signal-dim`; build button, input, select, dialog, table on them. Fix `HexBadge` (pointy-top, no legacy `.hex`), `StatusPill` (square), team colours (no green, chartreuse or amber). Remove green from non-territory uses. New `PhaseStepper` for event lifecycle; `ActRail` kept but unused until its backend model exists. | M | R0 |
| R2 | **API types and data layer.** Generate types from `/openapi.json`; retype the existing wrappers; add TanStack Query; a typed `useCapabilities` and policy helpers in `platform/auth`. | M | R0 |
| R3 | **Labs** (sessions: launch, console, completion). First port because it is the newest code, already on competition tokens, and has no entry point in production today. Add the missing navigation entry and an experience picker instead of a hand-typed `?experienceId=`. | S | R1, R2 |
| R4 | **Exercise** (events list and detail, enrolment). Replace `canManageEvent` with a per-event policy from the backend (backend change, listed below). `PhaseStepper` in place of the current `ActRail` usage. | M | R1, R2, backend policy |
| R5 | **Authoring** (experiences, authoring spine, anchors, rules, context requirements, targets, sensors). Largest module. Logic is kept; presentation moves to the one token set. Anchor version, "has awards" and copy action (from migration 006) appear here. | L | R1, R2 |
| R6 | **Admin** (orgs, users, teams, members, Proxmox). Rewritten on the new primitives; simple CRUD. | M | R1, R2 |
| R7 | **Removal.** Old shell, nav registry, neon CSS, identicons, unused `ui` files, `null` stubs, `dev-preview`, unused dependencies, `docs/frontend/*` (archived), `reset_forgerange_frontend.sh`. Under option C: Next itself, `middleware.ts`, the systemd Node unit. | S | R3–R6 |
| R8 | **Deployment.** Release directory per build (0d); nginx serving static files and proxying `/api`, `/uploads` and the console WebSocket on one origin (option C) or the patched `next start` (staying on Next). | S | R7, 0d |

R3 to R6 are independent of each other once R1 and R2 exist, and each is
shippable alone.

## Backend work the plan needs

Small, and each is its own approved change:

| Needed for | Change |
|---|---|
| R4 | Per-event policy in event responses (`can_manage`, `can_enroll`, with reasons), following authoring-policy. Removes the known `canManageEvent` violation. |
| R2 | Make `/openapi.json` complete enough to generate from: response models on the routes that return bare dicts. Found during R2, fixed as met. |
| R3 | An endpoint listing experiences the caller can play (today the play page needs the ID typed in). |
| R5 | Authoring policy to report `archived` as locked. The backend now rejects anchor writes on archived experiences, but `compute_authoring_policy` still reports every facet as editable for them. Needs a golden test first, per the contract. |
| Later | Narrative-acts model for `ActRail`. Recorded gap; not part of this plan. |
| Later | Real-time channel (backend relays to WebSocket/SSE). `platform/realtime` is created empty in R0; nothing subscribes until the scoreboard is built. |

## What is deliberately not in this plan

- Scoreboard, city/territory map, digital twin, economy. The layout leaves
  room (`platform/viz`, `features/economy`); building them is separate work.
- Global experiences (see `docs/global_experiences_plan.md`). Its frontend
  part (global badge, read-only view, copy action) lands in R5 if approved
  before R5 starts, otherwise as a follow-up.
- Monorepo or package extraction.

## Risks

| Risk | Mitigation |
|---|---|
| Two structures in the tree for the duration | One module per change, old route deleted in the same change; R7 is a checklist, not a discovery |
| Ported page behaves differently when logged in | Walkthrough per step with a QA admin and a QA instructor against a backend on a spare port; the audit never observed pages behind auth |
| Generated types expose more drift than the one known case | Wanted outcome. Each mismatch is fixed at the wrapper, or reported if the backend is the one that is wrong |
| Option C: a Next convention in a "keep" file that was missed | The 28 files importing `next/*` are listed and converted in R0 before any page is ported |
| The current frontend rots while the restart runs | Close 0c now; only security fixes go to the old tree |

## Decisions (2026-11-16)

1. **Framework: option C, a Vite SPA.** Router: **TanStack Router** (typed
   params and search, pairs with TanStack Query).
2. **0c** deployed 2026-11-16, independent of the restart.
3. **First module: Labs.**
4. **Same-origin behind nginx: yes.** R0 documents the session cookie flags
   (HttpOnly, Secure, SameSite) and the CSRF stance explicitly.

Additions to the steps:

- **R0:** cookie and CSRF document, as above.
- **R1:** keep a dev-only primitives preview route, excluded from production
  builds.
- **R3 (Labs):** a performance budget for student-facing routes. Students run
  low-powered laptops; a bundle-size limit is set and checked in the build,
  so exceeding it fails the build.
