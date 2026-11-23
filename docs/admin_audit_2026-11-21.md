# Admin foundation audit — 2026-11-21

Purpose: before building the "network service identification" walkthrough,
find out what the admin (super_admin) and instructor surfaces can actually
do against a clean DB. Method: the live route table (`app.main:app`), the
frontend `page.tsx` files, `frontend/lib/nav/navRegistry.ts`, and the live
DB (read-only). Nothing here was exercised in a browser; "page exists" means
the file has real code, not that it works.

State of the DB at the time: cleaned 2026-11-21 (see
`db/maintenance/2026-11-21_clean_test_data.sql`). One org (Dire Wolf
Security), three users (admin, instructor, newflow), zero experiences.

## 1. Entity coverage

API: C/R/U/D = create / read / update / delete routes exist.
Page: "real" = more than a placeholder.

| Entity | API | Page | Notes |
|---|---|---|---|
| organizations | CRUD | real `/admin/orgs` | |
| users | CRUD + password | real `/admin/users` | |
| teams, team members | CRUD | real `/admin/teams`, `/admin/teams/[id]/members` | |
| team roles | CRUD | **placeholder** `/admin/team-roles` | API ready |
| events | CRUD + event-teams | real `/events`, `/events/[id]`; **placeholder** `/admin/events` | split across two trees |
| experiences | CRUD, lifecycle, validation | real `/admin/experiences`, `[id]`, `[id]/authoring` | |
| anchors, rules, context reqs | CRUD | real, nested under an experience; **placeholder** `/admin/anchors` | |
| targets | CRUD + services, CVEs (add/remove), industries, MITRE, ICS, scoring, Proxmox metadata | real `/targets`, `/targets/[id]`; **placeholder** `/admin/targets` | |
| target instances | CRUD | none standalone (used inside experience authoring) | |
| target templates | CRUD | **none** | table empty, unclear role |
| sensors | CRUD + dimension support | real `/sensors`, `/sensors/[id]` | |
| Proxmox nodes | CRUD + connection test (platform admin only; fixed 2026-11-21, it used to refuse everyone) + TLS certificate pinning (migration 011): test shows the presented SHA-256, admin pins it, API, login test and console relay then refuse any other certificate | real `/admin/proxmox` (built 2026-11-21) | unpinned nodes still connect unverified and are flagged "not verified"; the test route no longer has its own login code |
| Proxmox VMs (`proxmox_vms`, 27 rows) | inventory + cull record (`/api/infrastructure`) | section of `/admin/proxmox` ("Provisioning log") | records, not live state. Live guests and templates come from Proxmox (`/nodes/{id}/live`). "Select stale" (`/nodes/{id}/stale-records`) flags records matching no live guest by id and name; verified against the real node 2026-11-23: 24 of 27 stale |
| background services (`service_heartbeats`, migration 012) | node health checker, session worker and reconciler each report liveness every 15s; `GET /api/infrastructure/services` adds queue depth | "Background services" panel on `/admin/proxmox`, with a warning when sessions are queued and the worker is not running | report only: start/stop stays in systemctl. Units in `deploy/systemd/`. The worker is bound to one node (`DEFAULT_NODE_ID`) |
| Proxmox guest marks (`proxmox_guest_marks`, migration 009) | mark a live guest `platform` (runs ForgeRange) or `development` (build/test purgatory, optional group); both are refused by `ProxmoxClient.stop_vm`/`destroy_vm` and not eligible as target/experience VMs | Purpose column in Live inventory | keyed on VM id, not name; unmarked guests unchanged. Promotion out of development (to a template/target) is not built yet |
| network bridges (5 rows) | `/nodes/{id}/bridges`: live bridges joined to the session pool; add an existing bridge to the pool (refused for the management bridge and for any bridge a marked guest uses; fails closed if a guest config is unreadable), remove from pool, release | "Host and network" on `/admin/proxmox` | never creates or changes bridges on the host. Flags pool bridges marked available that still have guests attached (verified 2026-11-23: `vmbr1_p01` has leftovers from session 4400c6d6) |
| node host metrics | `/nodes/{id}/host`: real CPU, memory, load, uptime, version, storage; shown beside the hand-set session capacity | "Host and network" on `/admin/proxmox` | capacity is still set by hand and not derived from the metrics |
| CVEs (`cves`, 1 row) | only via a target (list/add/remove) | none | no catalogue to browse or edit |
| services, industries | read-only dictionaries | none | both tables are empty, so target pickers have nothing to offer |
| frameworks (1), dimensions (5) | read-only | none | no write path at all |
| skills (2), skill rules (10) | read-only | none | |
| skill nodes (6), objectives (2) | **none** | none | |
| mode overlays (3) | **none** | none | |
| MITRE reference (`mitre.*` schema) | read-only dictionary | none | see finding 4 |

## 2. Navigation

Fixed 2026-11-21. `navRegistry.ts` used to link to 14 routes that do not
exist. Entries without a page are now flagged `planned: true` and filtered
out of `NAV_ITEMS` (the design is kept; remove the flag when the page ships).
"My Assignments" became "Play" -> `/sessions/play`; Teams and Users under
Organization now point at `/admin/teams` and `/admin/users`. All 11 visible
entries resolve to a page. Still open: a super_admin sees Teams and Users
twice (Organization and Administration groups); whether an instructor is
allowed through the backend for `/admin/teams` and `/admin/users` has not
been checked.

## 3. Instructor and player

- The instructor can reach `/admin/experiences`, `/targets`, `/sensors`,
  `/events`. Whether each is capability-gated correctly for the instructor
  role has not been checked here.
- A player has no working landing page: the "My Assignments" link goes to
  `/play` (does not exist). `/sessions/play` exists but nothing links to it.
- Sessions cannot run end to end today: the session worker has no systemd
  unit, and flags are not planted in VMs (known deferred item).

## 4. Findings to verify

1. **Admin cannot manage the infrastructure it depends on.** Proxmox VMs,
   bridges, CVEs, services, industries, skill nodes, objectives and mode
   overlays have no admin API or page, and several of those tables are
   empty or hold rows nobody can see.
2. **Reference data has no write path.** Frameworks, dimensions, skills:
   new ones need SQL.
3. **Experience-to-target link.** The authoring page picks *target
   instances*; there is no screen that creates a target instance for a
   target. Check how an instructor is meant to assign a VM to an experience.
4. **MITRE and CVE data are loaded but unused (checked 2026-11-21).** The
   app's DB role can read them: `mitre.attack_tactics` 54,
   `mitre.attack_techniques` 1,954, `vuln.cve` 317,624. But
   `/api/dictionaries/mitre/*` returns a short hardcoded stub list and never
   queries `mitre.*`, and nothing reads `vuln.cve`. (The read-only MCP role
   is denied on `mitre`; that is the MCP role, not the app.) Fix: back the
   dictionary endpoints with `mitre.*`; add a CVE search over `vuln.cve`.
5. **Stray schemas.** `public` (anchors, targets, teams, users, xapi_*),
   `cws_ext` (bank, chat, resources) and `purser` look like earlier
   experiments. The app uses `forgerange` only. Not touched.
6. **Known gaps carried over:** `/api/sessions/{id}/complete` has no
   ownership check and the `play:*` bug; admin placeholders listed above.

## 5. Proposed order

Admin first (god view, everything the pipeline reads):
1. ~~Fix nav~~ (done).
2. Proxmox: nodes page, then a read-only VM and bridge inventory with a cull
   action (you asked for this).
3. Reference data: frameworks, dimensions, skills (and rules), objectives,
   skill nodes, services, industries, CVEs: list/view first, edit second.
4. Sensors and targets already work: re-check against a clean DB, including
   creating a target instance from a target.
5. Placeholders: team roles, events (merge the two trees), delete the dead
   `/admin/anchors` and `/admin/targets` stubs.

Then instructor (create content, users, teams, enroll), then player (start,
play, flags), then reporting. Single-player on-demand experiences only until
that works end to end.
