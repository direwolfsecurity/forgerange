# ForgeRange frontend audit — 2026-11-16

Read-only pass. Nothing in the repo was modified, installed, or migrated except
this file. The build and dev-server checks ran in an isolated copy outside the
repo (see "Build and tooling"), because a production `next start` is serving
from `frontend/.next`.

Structure follows `docs/cleanup_and_db_adoption_brief.md`: status first, then
findings, then a proposed decision, then what is deferred.

---

# STATUS — 2026-11-16

| Check | Result |
|---|---|
| `tsc --noEmit` | Pass, 0 errors |
| `eslint .` | Pass, 0 errors, 19 warnings |
| `next build` (isolated copy) | Pass, 29 routes |
| `next dev` (isolated copy, port 3111) | Ready in 0.5 s, probed routes compile and return 200/307 |
| Frontend wrappers vs. backend routes | 114 wrapper calls, all match a live route by method and path |
| Backend route table | 163 entries, read from the FastAPI app object (not docs) |
| `npm audit --omit=dev` | 6 advisories: 1 critical, 5 high |
| Last commit | `459a06c`, 2026-07-04 |
| Working tree | Dirty: the 2026-07-08/09 sessions slice is uncommitted |

Not run: `bash scripts/check_all.sh` (its frontend half is the lint and
type-check above; the backend asserts were not re-run this pass) and the pytest
suites. No page was exercised while logged in, so runtime behaviour behind
auth is read from code, not observed.

## Needs attention before any frontend plan

These are outside the "repair vs. restart" question and apply either way.

1. **The live frontend runs Next 16.0.3, which has a critical RCE advisory**
   (GHSA-9qr9-h5gf-34mp, React flight protocol; fixed after 16.4.0, latest is
   16.4.6). `forgerange-frontend.service` runs `npm run start` as `www-data`,
   listening on all interfaces at :3000. The fix is a version bump, which needs
   your approval because it is an install.
2. **A week of work is uncommitted and partly live.** The sessions slice
   (session queue, worker, reconciler, console proxy, completion view,
   migrations 004 and 005, noVNC) exists only in the working tree. The live
   backend (restarted today 13:35) is already serving the uncommitted session
   routes. The live frontend is still the 2026-07-04 build, so `/sessions/*`
   returns 404 in production while working in dev.
3. **An OpenSSH private key is committed at the repo root** (`yes`, with
   `yes.pub`). It looks like an `ssh-keygen` prompt answered with "yes". If the
   key is in use anywhere it should be rotated; removing it from history is a
   separate decision.
4. **Running `npm run build` in `frontend/` writes into the directory the
   production server serves from.** Nothing documents this. Any future build
   there should be treated as a deploy.

---

# LOCKED — not revisited

Per your instruction, these were treated as fixed and the audit only checked
conformance:

- DB-first; `db/schema.sql` is authority.
- Plain SQL migrations via `db/apply.sh`; no Alembic, no `create_all`.
- Event vs. Experience split.
- Backend-authoritative capabilities.
- `require_same_org()` tenant isolation.

---

# FINDINGS 1 — Re-orientation: docs vs. code

## Where we left off

- Committed history ends 2026-07-04 with Pillar 1 content authoring complete
  (targets, anchors, sensors) and the design mockup commit.
- Uncommitted, dated 2026-07-08/09: the play/session slice. 15 tracked files
  modified (+908 lines, mostly `runtime/`), about 25 untracked paths including
  `app/routes/sessions.py`, `app/routes/console_proxy.py`,
  `runtime/session_worker.py`, `runtime/reconciler.py`, `runtime/evidence/`,
  `frontend/app/(authed)/sessions/`, and `db/migrations/004`, `005`.
- `db/schema.sql` is modified, which suggests 004/005 were applied and
  re-dumped. I did not query the live DB to confirm.
- No memory note or brief entry covers the sessions slice.

## CLAUDE.md — what no longer matches

| CLAUDE.md says | Actual |
|---|---|
| "`frontend_old/` is dead" | Deleted in `554cbb8`; the directory no longer exists. |
| Layout: "`db/`, `migrations/` — … there are two competing mechanisms" | `migrations/` and `alembic.ini` are gone. Contradicts the file's own Database section. |
| "top-level `README.md` is a Phase-1 scaffold and is out of date" | README was rewritten as a short pointer in Tier 0. |
| `./run.sh` is how the backend runs (127.0.0.1:8000) | True for the script. Not mentioned: two systemd units run production from this same checkout — `forgerange.service` (uvicorn, 0.0.0.0:8000) and `forgerange-frontend.service` (`next start`, :3000). |
| "The frontend mirrors this in `frontend/lib/capabilities/`" | Since Tier A the capability set is fetched from `/api/me/capabilities`. `lib/capabilities/` is now small predicate helpers over that set, not a mirror of `ROLE_CAPABILITIES`. |
| "`app/README.md` §4 … matches current practice for the CRUD parts" | Backend parts hold. Its frontend section (§3.2) describes `app/api/<entity>/route.ts` proxy routes; none exist. |
| (absent) | No mention of the competition design system (`comp-*` tokens, `components/competition/`), the sessions/console/worker stack, `runtime/evidence/`, or the reconciler. |
| (absent) | Next 16 deprecates the `middleware.ts` convention in favour of `proxy`; the build warns on every run. |

One correction to the request itself: step 2 says to verify against "the Flask
routes". The backend is FastAPI. I verified against the FastAPI route table.

## The brief — what no longer matches

- The opening context ("frontend is known-not-ready and out of scope", "58
  tables … currently empty", "`db/migrations/` stays empty") is superseded.
  There are five migrations. Table emptiness was not re-checked.
- The living record stops at 2026-07-04 (Frontend Tier A). It has no entry for
  Tier B (events UI), Pillar 1 (targets/anchors/sensors), the instructor
  `content:write` grant, or the sessions slice. Those exist only in commit
  messages and memory notes.
- "Still-decorative capabilities (`content:*`, `play:*` …)" is stale:
  `content:read`/`content:write` are enforced on targets, anchors and sensors;
  `play:access` and `play:submit` are enforced in the uncommitted session
  routes.
- "Analytics is delegated to Grafana/LRS; in-app analytics views are dropped":
  the nav registry still carries three analytics entries.

## The mockup vs. what was built

`docs/design/event_surface.html` landed in the last commit, after the
primitives. The memory note for Tier B says the primitives were built from a
prose spec because the mockup file did not exist yet. They diverge:

| Element | Mockup | Implementation |
|---|---|---|
| Colour tokens | `--base`, `--panel`, `--line`, `--signal`, `--telemetry`, `--hold`, text | Same values as `comp-*`. `--raise` and `--signal-dim` are missing. |
| Hex shape | Pointy-top | `HexBadge` uses the legacy global `.hex` class from the neon pack, which is flat-top. |
| Team colours | red / blue / green / violet | crimson / violet / azure / chartreuse |
| ActRail | Five incident acts (Recon → Recovery) as tabbed blocks | Five event phases (Registration → Archive) as a dot rail |
| DimensionStrip | Story, Territory, Economy, Service health, Adversary; five-column grid with values | Detection, Containment, Eradication, Recovery, Reporting; empty placeholder bars |
| StatusPill | Square-cornered, amber | Fully rounded; amber for live, cyan for enrolling |
| Top bar, brand mark, footer status line | Present | Not built; events render inside the admin shell |

---

# FINDINGS 2 — Frontend audit

## Shape

- Next.js 16.0.3 (App Router, Turbopack), React 19.2.0, Tailwind 4.1.17,
  TypeScript 5.9.3, ESLint 9. Node 20.19.5.
- 150 tracked files, about 16,800 lines of source.
- Routing: `app/login`, and everything else under the `(authed)` route group.
  Admin and authoring pages live under `/admin/*`; newer surfaces sit at the
  top level (`/events`, `/targets`, `/sensors`, `/sessions`).
- Auth: `middleware.ts` redirects to `/login` when the `session` cookie is
  absent, for `/admin`, `/events`, `/targets`, `/sensors`. `/sessions` and `/`
  are not in the matcher; they rely on the `(authed)` layout redirecting after
  a 401.
- State and data fetching: no data library. 63 of 92 component files are client
  components; pages fetch in `useEffect` with local `useState` for loading and
  error. One React context (`AppShellContext`) carries `me`, `capabilities`,
  and scope. No caching, no shared invalidation, no real-time layer. Session
  status uses a `setInterval` poll.
- API access: everything goes through `lib/api/client.ts`. No direct `fetch`,
  no hardcoded hosts in components. The only fallback literal is the default
  in `client.ts` itself, and `next.config.ts` hardcodes
  `192.168.100.202:8000` for the `/uploads` rewrite.
- Types are hand-written per wrapper file. There is no generation from
  `/openapi.json`.

## Endpoint match

All 114 wrapper calls resolve to a live route with the right method. Two
caveats:

- `GET /api/experiences`, `POST /api/sessions/` style mismatches on trailing
  slashes are papered over by FastAPI's 307 redirect. It works; it costs a
  round trip per call.
- Path and method match does not mean shape match. I compared response
  schemas for eleven endpoints. Ten match. **`ExperienceOut` does not:** the
  frontend type declares `lifecycle_state`, `org_id`, and `updated_at`; the
  backend schema returns none of them. Consequences in the UI:
  - the experiences list shows "draft" for every experience;
  - the anchors pages compute `isLocked = lifecycle_state === "operational"`,
    which is never true, so an operational experience's anchors look editable
    (whether the backend rejects the write was not tested);
  - the experience detail shows an empty Organization ID.
- Also drifted: `CurrentUser.platform_roles` does not exist in `UserOut`, and
  `me.org_id` is typed non-null where the backend allows null.

## Per-page table

"Design" column: **B** = `comp-*` tokens and competition primitives; **pre-B** =
the older neon/shadcn admin theme; **hybrid** = both.

| Route | Backend calls | Design | Client-side permission logic | Green / hex outside territory |
|---|---|---|---|---|
| `/login` | `POST /api/login` | pre-B | None | None |
| `/` | none | pre-B | None | None |
| `/admin`, `/admin/events`, `/admin/anchors`, `/admin/targets`, `/admin/proxmox`, `/admin/team-roles` | none — each renders `null` | — | — | — |
| `/admin/orgs` | orgs, teams, users, team members (GET) | pre-B | `canReadOrgs/Teams/Users` helpers | None |
| `/admin/users` | users CRUD, password reset | pre-B | Helpers, plus an inline `isPlatformAdmin` that decides whether the Admin role option is offered | None |
| `/admin/teams` | teams CRUD | pre-B | Helpers, plus inline `isPlatformAdmin` | None |
| `/admin/teams/[id]/members` | team, members CRUD, teams list | pre-B | Helpers | None |
| `/admin/experiences` | `GET /api/experiences` | pre-B | Inline `content:read` check (backend gates this on `experience:read`; nav uses `experience:read`) | None |
| `/admin/experiences/[id]` | experience, lifecycle, validation, anchors, sensors-by-experience, target instances | pre-B | Inline `content:read` check | Green badges for readiness status (via authoring components) |
| `/admin/experiences/[id]/authoring` | authoring-policy, experience, validation, dimensions, sensors, target instances; lifecycle transition and frameworks facet PUT via components | pre-B | Driven by the backend policy map. This is the cleanest page for permissions. | Tailwind `green-*` for "green" facet status, the lifecycle chip, and the transition button |
| `/admin/experiences/[id]/anchors` | anchors CRUD, experience, dimensions, frameworks | pre-B | Helpers; lock state derived client-side from a field the backend does not send | None |
| `/admin/experiences/[id]/anchors/[anchorId]` | rules and context requirements CRUD, dictionaries, target instances | pre-B | Same as above | None |
| `/admin/experiences/[id]/participants/[pid]/anchors` | read anchors, award trace, participant state | pre-B | None (relies on backend 403) | None |
| `/targets` | targets CRUD, target-types | pre-B | Helpers, plus inline `isWildcard` to decide who may touch global targets | None |
| `/targets/[id]` | target, industries, services, CVEs | pre-B | Same | None |
| `/sensors` | sensors list/delete, sensor-types | pre-B | Helpers | None |
| `/sensors/[id]` | sensor, dimension-support CRUD, dimensions, dictionaries | pre-B | Helpers | None |
| `/events` | events list/create | hybrid: B primitives, pre-B Dialog/Button/Input | **Re-derives a backend rule:** `canManageEvent` combines `event:manage`, the caller's org, and "platform events are super_admin only" | ActRail marks completed phases in hold-green |
| `/events/[id]` | event, event teams, enroll, teams list | hybrid | Same `canManageEvent`, duplicated | ActRail green as above. HexBadge on teams is correct use. |
| `/events/dev-preview` | none | B | None | Preview page for the primitives; shipped in the production build |
| `/sessions/play` | `POST /api/sessions/`, status poll | B | None (backend 403) | "Running" label and the console link are hold-green |
| `/sessions/[id]` | `GET /api/read/sessions/{id}/completion` | B | `canReadSessionCompletion` helper | Awarded-anchor tick is hold-green |
| `/sessions/[id]/console` | status, then WebSocket `/api/sessions/{id}/console/socket` | B tokens, no primitives | None | "connected" state is hold-green |

### Permission logic, summarised

- The capability *set* does come only from `/api/me/capabilities`. No page
  reads `user.role` to gate anything.
- What is still client-side:
  1. `canManageEvent` on both events pages (org comparison plus the platform-
     event rule). This is the one place the frontend re-implements a backend
     policy. The fix that matches your locked decision is a per-event policy
     in the response, the way authoring-policy works.
  2. `isPlatformAdmin` / `isWildcard` inline checks on users, teams and
     targets pages.
  3. `lib/capabilities/*.ts` helpers encode which capabilities imply read or
     write for each area (for example "`content:write` implies read").
  4. The `Capability` union in `lib/nav/navRegistry.ts` is a hand-kept copy of
     the backend vocabulary.
  5. `/admin/experiences` gates on `content:read` while the route it calls is
     gated on experience capabilities.

### Green and hex, summarised

- Inside the competition theme, hold-green is used for four non-territory
  meanings: act completed, session running, console connected, anchor awarded.
- The mockup itself uses hold-green for the act tick, "range online", and the
  service-health bar, and includes a green team colour. The rule as you stated
  it and the mockup disagree; this needs a ruling (see Open decisions).
- `--comp-team-4` is chartreuse, which reads as green next to hold-green.
- Pre-B code uses green freely as "success": Tailwind `green-*` in five
  authoring components, `--fr-success`, `.glow-green`, `.border-green`,
  `.fr-btn-green`.
- Hex outside territory: user-avatar identicons (`hexcell` variant),
  `.fr-btn-hex`, `.fr-hex-glow`, a `hex` prop on `neon-button`, and a
  `fr-tab-hex` style that `components/ui/tabs.tsx` injects into `<head>` at
  module load. None of these are imported by any page today.

## Navigation

`lib/nav/navRegistry.ts` (535 lines) defines 35 items. Eight point at working
pages. Five point at the `null` stub pages under `/admin`. The rest point at
routes with no page: `/play`, `/submissions`, `/content`, `/content/create`,
`/content/library`, `/teams`, `/teams/roles`, `/events/manage`, `/analytics`,
`/leaderboards`, `/infrastructure/proxmox`, `/organization/users`,
`/platform/organizations`, `/account/profile`. Nothing links to `/sessions/*`;
the play page needs `?experienceId=` typed by hand.

## Build and tooling

- Tailwind v4 is configured correctly: CSS-first via `@import "tailwindcss"`
  and `@theme inline` in `app/globals.css`, `@tailwindcss/postcss` in
  `postcss.config.mjs`, no leftover `tailwind.config.*`.
- `globals.css` is 524 lines. About 100 are tokens (admin and competition);
  about 270 are the "neon palette pack" (glows, hex utilities, `.fr-btn-*`),
  of which only `.hex` is used.
- `@theme` maps `--font-sans` to `--font-geist-sans`, which nothing defines.
  The admin side falls back to the browser default font.
- The competition fonts are loaded twice, in identical `events/layout.tsx` and
  `sessions/layout.tsx`.
- `components.json` aliases `@/hooks`; there is no `hooks/` directory.
- A stray empty `package-lock.json` sits at the repo root, and
  `reset_forgerange_frontend.sh` (the original Base44 import script, which
  starts with `sudo rm -rf` of `frontend/`) is still tracked.
- `docs/frontend/` holds seven "canon" documents last touched 2026-01-31. They
  predate Tier A and describe the older structure.

## Dependency health

Outdated (current → latest):

| Package | Current | Latest | Note |
|---|---|---|---|
| next, eslint-config-next | 16.0.3 | 16.4.6 | Security; pinned exactly, so `npm update` will not move it |
| react, react-dom | 19.2.0 | 19.3.1 | Pinned exactly |
| tailwindcss, @tailwindcss/postcss | 4.1.17 | 4.3.5 | In range |
| zod | 4.1.13 | 4.6.7 | High advisory below 4.6.6 |
| lucide-react | 0.554.0 | 1.73.0 | Major |
| @hookform/resolvers | 5.2.2 | 7.0.6 | Major; unused |
| Radix packages (12) | — | minor bumps | In range |
| typescript | 5.9.3 | 7.0.2 | Major |
| eslint | 9.39.1 | 10.15.0 | Major |

Advisories: `next` (critical), `postcss` and `sharp` (high, both pulled in by
next), `source-map-js` (high), `zod` (high). Bumping next to 16.4.6 clears the
first three.

Unused dependencies (imported only by files that nothing imports, or not at
all): `@hookform/resolvers`, `react-hook-form`, `zod`, `vaul`,
`@radix-ui/react-scroll-area`, `-separator`, `-tabs`, `-tooltip`.

Dead code, about 2,300 lines:

- `components/forge-identicons.tsx` (686) and `lib/identicons.ts` (294)
- Twelve `components/ui` files with no importer: `drawer`, `drawer-base`,
  `ForgeSelect`, `form`, `neon-button`, `pagination`, `scroll-area`,
  `select-shadcn`, `separator`, `table-toolbar`, `tabs`, `tooltip`
- `components/authoring/PublishableTab.tsx`, `lib/useDictionary.ts`,
  `lib/validation.ts`, `types/navigation.ts` (empty)
- Six `null` placeholder pages
- Unused wrappers: proxmox, team roles, skills, most of `readAnchors`

---

# PROPOSED DECISION — Repair vs. restart

Not locked. This is my recommendation for you to accept, change, or reject.

## Recommendation

**Restart the structure, port the working parts.** A new application shell and
folder layout built in place inside `frontend/`, with the verified pieces moved
across rather than rewritten. Not a blank-repo rewrite, and not a repair of the
current layout.

## Where I disagree with the framing

1. **"Built file-by-file through copy/paste" describes about half of it.** The
   admin pages, `components/ui`, the neon CSS, the nav registry and the
   authoring components date from November 2025 to January 2026. But the API
   layer was re-synced in July, and events, targets, sensors, anchors and
   sessions were written in July against the current backend. That newer half
   compiles clean and matches 114 of 114 routes. Throwing it away buys nothing.
2. **The real problems are structural, and a repair would not fix them.** Two
   design systems with no plan to converge; every page hand-rolling fetch
   state; hand-written types that have already drifted once in a way that
   breaks a lock check; a flat route tree that does not map to the modules you
   want to split; a nav registry where three in four entries go nowhere. Those
   are reasons to restart the skeleton. They are not reasons to rewrite a
   working targets page.
3. **A restart does not address the urgent items.** The Next RCE, the
   uncommitted sessions work, and the build-is-a-deploy coupling exist
   regardless. I would do those first, as their own small approved steps, so
   the restart begins from a committed, patched baseline.

## Keep, rework, drop

| | Items | Why |
|---|---|---|
| **Keep as-is** | `lib/api/client.ts` and the per-domain wrappers; `lib/authoring/` adapters and types; the capability bootstrap in the authed layout; `sessions/*` pages and the noVNC console; `CompletionTimeline`; `Panel`, `SectionHead` | Verified against the backend; small; no design debt |
| **Keep, rework** | `HexBadge`, `ActRail`, `StatusPill`, `DimensionStrip` (re-align to the mockup once the green/hex ruling is made); events list and detail (remove `canManageEvent`, replace pre-B dialog controls); targets, sensors and anchors pages (logic is sound, restyle onto one token set); authoring views and `LifecycleHeader` (policy-driven, the best pattern in the codebase; restyle only) | Behaviour is right, presentation or permission handling is not |
| **Rewrite** | Orgs, users, teams, team-members pages; app shell, sidebar, topbar; nav registry; login | Oldest code, simple CRUD, cheaper to rebuild on the new primitives than to restyle |
| **Drop** | Neon palette pack in `globals.css`; identicons; the twelve unused `ui` files and the `-base`/`-shadcn` duplicates; `null` stub pages; `events/dev-preview` from production; unused dependencies; `docs/frontend/*` canon docs (archive); `reset_forgerange_frontend.sh` | Dead or superseded |

Rough size: about 7,000 lines carry over, about 2,300 are deleted outright,
and the remainder is rewritten or restyled.

## What the restart would look like

**One design system.** Promote the `comp-*` tokens to the single app theme and
rebuild the handful of form controls (button, input, select, dialog, table) on
them. Admin and authoring screens become a quieter density of the same system,
not a second theme.

**Feature folders that match your module split.**

```
frontend/
  app/                      routes only: thin pages that compose features
    login/
    (app)/
      exercise/             events, enrollment, teams, scoreboard
      labs/                 session launch, console, completion
      authoring/            experiences, anchors, targets, sensors
      admin/                orgs, users, infrastructure
      economy/              later
  features/
    exercise/  labs/  authoring/  admin/  economy/
      api/ components/ hooks/
  platform/
    api/          client, generated types
    auth/         me, capabilities, per-resource policy helpers
    realtime/     one subscription layer
    design/       tokens, primitives
    viz/          map, city, twin, scoreboard rendering
```

Rule: a feature may import from `platform/`, never from another feature. An
ESLint boundary rule enforces it. That gives you the seam for "exercise manager
alone" without paying for a monorepo now; if a module is later split out, its
folder and `platform/` are what move.

**Generated API types.** Generate TypeScript types from the backend's
`/openapi.json` and type the existing wrappers with them. This removes the
class of bug that hid `lifecycle_state`, and it fits backend-authoritative
everything.

**A data layer.** Add a query cache (TanStack Query is the usual choice) so
loading, error, refetch and invalidation stop being hand-written per page.
This is also what real-time updates write into.

**Real-time through the backend.** For MQTT, the digital twin, and live
scoring, I recommend the browser never talks to the broker. The backend
subscribes and re-publishes over WebSocket or SSE, scoped by the same
capability and org checks as REST. `platform/realtime` exposes one
`useSubscription(topic)` hook that feeds the query cache. The console proxy
already follows this pattern.

**Visualization isolated.** City growth, the twin and the scoreboard are
canvas or SVG-heavy and will bring large libraries. Keep them behind
`platform/viz` with lazy loading so the authoring and admin screens stay
light and so the rendering choice can change without touching features.

**Permissions.** Coarse gating from `/api/me/capabilities` as today. Anything
per-resource comes from a policy object in the backend response, following
authoring-policy. No org comparisons in components.

## Tradeoffs

| | Repair in place | Restart structure, port parts (recommended) | Blank rewrite |
|---|---|---|---|
| Time to first visible result | Shortest | Medium; shell and one feature first | Longest |
| Fixes two-theme split | Only with a restyle of every page anyway | Yes | Yes |
| Fits module split | No | Yes | Yes |
| Risk of losing verified behaviour | Low | Low to medium; ported code keeps its API layer | High; 114 call sites re-derived |
| Period with two structures in the tree | None | Yes, until porting finishes | None, but nothing works until late |

The main cost of my recommendation is the in-between period where old and new
routes coexist. I would bound it by porting one module at a time and deleting
the old route in the same change.

---

# OPEN DECISIONS — yours to make

1. **Green and hex rule vs. the mockup.** The mockup uses hold-green for
   completed acts, "range online", and service health, and has a green team
   colour. Either the rule is "green means held, nothing else" and the mockup
   and four current usages change, or green also covers "nominal/complete" and
   the rule is restated. I would pick the strict rule and use the text-dim or
   telemetry colour for done/connected, because territory then stays readable
   at a glance on a scoreboard.
2. **ActRail meaning.** Incident-narrative acts (mockup) or event lifecycle
   phases (built)? They are different data; the backend only has phases today.
3. **Stay on Next.js?** The app is entirely client-rendered behind cookie auth
   to a separate API, so it uses almost none of what the Next server offers,
   and that server is where the RCE lives. A static SPA build would remove the
   Node process in production. I lean towards staying on Next, patched, for
   this restart, because every kept file ports unchanged and changing framework
   at the same time doubles the risk. Worth revisiting if the Node server
   becomes a maintenance burden.
4. **Order of the pre-work.** My suggested order: commit the sessions slice,
   bump Next to 16.4.6, then start the restart. Each needs your go-ahead.
5. **The committed SSH key.** Rotate, and decide whether to scrub history.

---

# DEFERRED — not part of this pass

- Any code, dependency, or schema change. Nothing was approved.
- Backend asserts (`check_all.sh`) and pytest: not re-run.
- Logged-in runtime walkthrough of each page.
- Confirming migrations 004/005 are applied on the live DB.
- Whether the backend rejects anchor writes on an operational experience (the
  UI lock is broken; server-side enforcement untested).
- Updating `CLAUDE.md` and the brief's status section with the mismatches
  listed above.
- Choice of visualization and real-time libraries; the architecture above
  leaves room without picking them.
- Monorepo or package extraction for the module split.
