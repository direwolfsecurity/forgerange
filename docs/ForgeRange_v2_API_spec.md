# ForgeRange V2 – Backend API Specification (Canonical)

This document defines the **authoritative backend API contract and persisted domain model** for **ForgeRange V2**.
It is the single source of truth for frontend ↔ backend communication and backend domain reality.

If this document conflicts with code or assumptions, **this document wins**.

---

## 0. Authorization Model (Global)

ForgeRange V2 uses **capability-based authorization**, not role-gated routing.

### Key Principles

* Capabilities are evaluated **per request**, with optional scope:

  * organization
  * event (multi-party container: competition, bracketed series, exercise)
  * experience (single lab/scenario — may optionally belong to a parent event)
  * team
* **Platform administrators** (`platform:admin`) bypass all scope checks.
* Non-platform users are strictly **organization-scoped**.
* Roles exist only as **configuration presets** for capabilities.
* Frontend UI may disable actions, but **backend enforcement is authoritative**.

### Common Capability Families

| Capability          | Meaning                            |
| -------------------- | ---------------------------------- |
| `directory:read`    | Read users and directory data      |
| `directory:write`   | Create/update/delete users         |
| `org:read`          | Read organization data             |
| `org:manage`        | Create/update/delete organizations |
| `teams:read`        | View teams                         |
| `teams:write`       | Manage teams                       |
| `event:read`        | View events (the multi-party container) |
| `event:manage`      | Manage events (the multi-party container) |
| `experience:read`   | View experiences (single labs/scenarios) |
| `experience:write`  | Author/manage experiences, incl. lifecycle transitions |
| `infra:read`        | View infrastructure                |
| `infra:write`       | Manage infrastructure              |
| `analytics:read`    | View analytics                     |
| `analytics:export`  | Export analytics                   |
| `platform:admin`    | Platform-wide authority            |

---

## 1. Authentication

### POST `/api/login`

Authenticate a user and set the `session` HttpOnly cookie.

```json
{
  "username": "string",
  "password": "string",
  "code": "string"
}
```

`code` is optional: a phone code or a recovery code, only for someone who turned that on. Without it (or when it is
wrong) they get a 403. Wrong tries are limited everywhere a password is taken: after 5 for one login from one address,
429 with `Retry-After` (1 minute, doubling to 15).

### `/api/me/phone-code`

An optional second step at login, for teacher and admin accounts (migration `043_phone_codes.sql`).

* GET — `{allowed, on, recovery_left}`
* POST `/start` `{password}` — `{secret, picture}`: the key and its QR code. Nothing changes yet
* POST `/confirm` `{code}` — turns it on and answers `recovery_codes`, once
* POST `/off` `{password, code}` — 204

---

### GET `/api/me`

Return the authenticated user's profile.

**Response:** `UserOut`

---

### DELETE `/api/logout`

Clear the `session` cookie.

---

## 2. Organizations

**Base route:** `/api/orgs`

**Authorization**

* `platform:admin` → all organizations
* `org:manage` → own organization only

**Endpoints**

* GET `/api/orgs`
* POST `/api/orgs`
* GET `/api/orgs/{org_id}`
* PUT `/api/orgs/{org_id}`
* DELETE `/api/orgs/{org_id}`

**Response type:** `OrgOut`

---

## 3. Teams

**Base route:** `/api/teams`

**Authorization**

* `teams:read`
* `teams:write`

---

## 4. Users (Directory)

**Base route:** `/api/users`

**Authorization**

* `platform:admin`
* `directory:read`
* `directory:write`

**Business rules**

* Non-platform users cannot create or delete administrators
* Non-platform users cannot move users across organizations

**Endpoints**

* GET `/api/users`
* POST `/api/users`
* GET `/api/users/{user_id}`
* PUT `/api/users/{user_id}`
* PUT `/api/users/{user_id}/password`
* DELETE `/api/users/{user_id}`

**Response type:** `UserOut`

---

## 5. Proxmox Nodes

**Base route:** `/api/proxmox`

**Authorization**

* `infra:read`
* `infra:write`

Every node has a `role` (migration `027_proxmox_node_role.sql`), asked when it
is added: `practice` (labs on demand), `infrastructure` (grey and white core),
`red` or `blue` (player servers). `practice_labs` is kept equal to
`role == "practice"`; a client that sends only `practice_labs` moves the role.

---

## 5a. Range Assets (inventory)

**Base route:** `/api/range/assets`

The devices the range is built from (core switch, edge routers, seat
firewalls, grey and white cell servers, Proxmox hosts) and how to reach them.
Descriptive only: nothing here logs in to or changes a device. There is no
password field; unknown fields are refused, and free text that looks like a
password or hash is refused. Migration `015_range_assets.sql`.

**Authorization**

* `platform:admin` (the range belongs to no org)

**Endpoints**

* GET `/api/range/assets` — list, filters `zone`, `kind`, `status`, `q`
* POST `/api/range/assets` — create
* GET `/api/range/assets/{asset_id}` — one asset
* PUT `/api/range/assets/{asset_id}` — partial update (send only changed fields)
* DELETE `/api/range/assets/{asset_id}` — remove the record (never touches the device)
* POST `/api/range/assets/import` — `{csv, apply}`; upsert by name, preview unless `apply`, all-or-nothing
* GET `/api/range/assets/export.csv` — the whole inventory in the import format
* GET `/api/range/status` — live status, `?refresh=true` to check now (else cached 60 s):
  per asset id `reach` (`up` / `down` / `not_checked` for not-deployed and retired / `no_address`),
  `how` (`ping` or `tcp/PORT`), `ms`, and `backup` (Oxidized `/v1/status` matched by
  `oxidized_name`: `success`, `no_connection`, `fail`, `never`, `not_in_oxidized`, plus `late`).
  `oxidized` summarises the backup server (`configured`, `error`, `healthy`, `failing`, `late`).
  Read-only: a ping or a TCP connect, never a login. Settings `FORGERANGE_OXIDIZED_URL` and
  `FORGERANGE_OXIDIZED_TOKEN` (scope `read`); unset means no backup column.

* GET/POST `/api/range/sync` — the inventory is the one device list. GET: what would be sent to the backup
  server (`devices` for Oxidized: those with `oxidized_name` + `oxidized_model` + `mgmt_address` and status
  building/built/verified; `teams` as team/seat rows for rangeplay; `left_out` with why), `last_send`, and
  `server` (oxidized-api `GET /v1/inventory`). POST sends now. It is also sent on its own a few seconds after
  any change to an asset, a team's equipment, or a team's name. Needs the token's `control` scope.
* GET `/api/range/ansible`, GET/POST `/api/range/ansible/runs`, GET `/api/range/ansible/runs/{id}?offset=N` —
  rangeplay on the backup server (oxidized-api `/v1/ansible`). POST body `{action: run|lines|show, limit,
  playbook, vars{dw_*}, lines[], parents, command, go}`; a dry run unless `go`. Admin log `range.ansible`.
* Assets now carry `oxidized_model`, `oxidized_group`, `ssh_port`, and (read-only) `added_by`
  (`hand`, `import`, `core_build`, `proxmox_server`, `practice_setup`, `backup_server`) and `added_ref`.
  ForgeRange adds what it builds: Proxmox servers, practice servers, the backup server, and every grey core
  box (`@@asset` lines from build-core.sh). The page has no CSV import any more (export stays; the
  `POST /api/range/assets/import` endpoint stays for scripts).

* GET `/api/range/map` — the network map, worked out from the addresses (no drawing by hand):
  `nodes` (networks and devices, each with its `parent` in the layout tree, `depth`, `island`),
  `links` (device to network, `kind` `data` or `mgmt`, `tree`), `teams` (name, colour, member
  login names only, device ids), `notes` (networks with no router, parts not joined to the core).
  An address may carry its network size (`172.31.101.2/30`, or `prefix` in JSON); without one it
  is a /24. Rules: `app/services/range_map.py`. Page `/admin/range/map`, live status from `/status`.

One address belongs to one device: create, update and import refuse an address that another
device already has (409, or an import row error naming the other device).

## 5f. Practice labs

Hands-on VM labs (pack type `lab`, migration `024_practice_lab_packs.sql`), loaded through the Content
library from the labs repo (`FORGERANGE_LABS_REPO`, default `direwolfsecurity/labs`, a second built-in
source; empty turns it off). Format: the labs repo's `LAB-PACKS.md`; checker and the five-level
instruction markup: `app/services/practice/lab.py`. Lab packs never show under Learn (`/api/learn/packs`,
progress, attempts: 404). Runs (migration `025_practice_runs.sql`): Play queues a run; the worker
(`python -m runtime.practice_worker`, unit `forgerange-practice`) builds it on a node with `practice_labs`
and removes it on Stop or at `expires_at`. Answering and scoring are the next step.

**Authorization:** anyone signed in (like Learn).

* GET `/api/practice/labs` — active labs: tasks, questions, total points, machines, credits
* GET `/api/practice/labs/{pack_id}` — query `level` (1..5, default 1): one lab's text at a Dreyfus level, addresses filled in
  (10.13.13.0/24; attacker .10, targets .50+): objective, intro, machines, tasks (only the parts the level
  shows), questions (`kind` text or flag), which levels offer hints. Never answers, hashes, setup or hint text.
* POST `/api/practice/labs/{pack_id}/runs` — body `{"level": 1..5}`: Play. 201 a run (`queued`); 409 if the
  student already has a lab going; 503 if no practice server is set up
* GET `/api/practice/runs/current` — the student's run that is not over yet, or null
* GET `/api/practice/runs/{run_id}` — one of the student's own runs (others: 404): state
  (`queued`, `starting`, `running`, `stopping`, `stopped`, `error`), progress text, place in line, time left,
  machines. Never flags, the server, VM numbers or error detail
* POST `/api/practice/runs/{run_id}/extend` — 30 more minutes, once (409 otherwise)
* POST `/api/practice/runs/{run_id}/stop` — Stop: the machines are destroyed
* POST `/api/practice/runs/{run_id}/answers` — `{question, answer}` → `{question, correct, already, tries, points, score, total_points, done}`. Own running run only (409 otherwise). Unlimited tries; a right answer counts once; text answers ignore case and extra spaces (or match an `answer_sha256`), flags must match this run's own flag. The text typed is not kept. Each try is an xAPI `answered` statement; all right adds `completed` with the score
* POST `/api/practice/runs/{run_id}/hints` — `{task}` → `{task, hint, first}`. Only at the lab's hint levels (403 otherwise). The first time, that task's unanswered questions are worth half (rounded up)
* GET `/api/practice/labs/{pack_id}/my-runs` — the student's own finished runs of this lab that got going (newest first, at most 20), each shaped like the run below: their results
* The run (GET `/api/practice/runs/{run_id}`, `/runs/current`) also carries `score`, `total_points`, `answers` (question id → `{correct, tries, points}`), `hints` (task id → hint text, for hints taken) and `done`. The questions and right answers are copied into the run at Play, so a new lab version mid-run changes nothing
* POST `/api/practice/runs/{run_id}/console` — asks Proxmox for the Kali console: `{ws_path, password}`. The socket path carries a one-time ticket good for 60 s; `password` is the one-time VNC password the console asks for (Proxmox `generate-password`, or the ticket on older Proxmox). Own running run only (409 when not running, 502 when Proxmox refuses)
* WebSocket `/api/practice/runs/{run_id}/console/socket?ticket=…` — the run's Kali screen (noVNC), relayed; needs the ticket from the POST above (4403 without it), negotiates the `binary` subprotocol

Practice servers (`app/routes/practice_servers.py`, migrations `026_practice_backup_server.sql` and `044_team_backups.sql`). **Authorization:**
platform admin only.

* POST `/api/practice-servers/fingerprint` — body `{"ip", "port"}`: the certificate the server presents now
* POST `/api/practice-servers` — body `{"ip", "name"?, "username", "password", "fingerprint", ...}`: set the
  server up over the Proxmox API with that login, once (never stored); 202 `{"job_id"}`; 409 if the certificate
  changed. Pool, bridges, role, user, ACLs, a new API token kept by ForgeRange, the backup server as storage,
  templates backed up or restored; saves it as a practice node
* GET `/api/practice-servers/jobs/{job_id}` — progress lines, `state` (running, done, failed), error, node id
* GET / PUT / DELETE `/api/practice-servers/backup-server` — the Proxmox Backup Server, for the templates and the teams' servers
  (`server`, `port`, `datastore`, `username` = PBS token id, `secret`, `fingerprint`); GET never returns the secret. `teams_ready`: the teams' servers can be connected to it
* GET `/api/practice-servers/backup-server/usage` — how full the datastore is (`total`, `used`, `avail` bytes; `full_at` unix time, in the past when it isn't filling up, null when too early to say) and `sections`: each team server's `server` name, `guests` backed up and `newest` backup. Reads only, with the saved token. 502 when the backup server doesn't answer
* POST `/api/practice-servers/backup-server/inspect` — logs in like connect (same login fields) and changes nothing: `version`, `datastores`, and `disks` that are empty (`name`, `size` bytes, `model`, `type`)
* POST `/api/practice-servers/backup-server/connect` — connect the backup server with its root password typed once (`ip`, `port` 8007, `username`, `password`, `fingerprint` confirmed through POST `/fingerprint` with port 8007, optional `datastore` when it has more than one, or `create`: `{name, kind: "folder", path}` (default `/mnt/datastore/<name>`) or `{name, kind: "disk", disk}` (an empty disk only: it is formatted ext4 and erased), made and waited for before the user and token). Makes user `forgerange@pbs` and token `forgerange@pbs!practice` there (DatastoreBackup + DatastoreReader on the datastore), keeps the secret encrypted; an existing token is kept when ForgeRange already has its secret. Then the same for the teams' servers: the namespace `teams`, the user `forgerange-teams@pbs` (DatastoreAdmin on that namespace only), a prune job for it and daily garbage collection when there is none. If that part fails, a line says why and the rest stands. Answers the saved server plus `lines` and `new_token`. 422 with a plain reason when the backup server refuses
* GET `/api/practice-servers/templates` — where each template the active labs need is (changes nothing): `servers`, `templates` (`name`, fixed VM `number` or null, `where` server → here | missing | unknown), `problems`, `copy_job` when a copy is running
* POST `/api/practice-servers/templates/copy` — copy missing templates to every practice server through the backup server now (202, `job_id`; the running copy's id when one is running). The lab worker does the same every 15 minutes
* GET `/api/practice-servers/templates/copy/{job_id}` — `state` (running, done, failed, busy), `lines`, `result` (as GET `/templates`, with restored | failed | blocked), `error`
* GET `/api/practice-servers/labs` — labs going now plus the last 12 hours (newest first, at most 100): handle, lab, level, state, `failed`, server, bridge, progress and the real `error` students never see

Team servers (`app/routes/team_proxmox.py`, checks in `app/services/lockdown/`). **Authorization:** platform admin only.

* GET `/api/getting-started` — the first steps of a new ForgeRange, for the teacher's Home: `has_server`, `can_add_server`, `classes`, `players`, `teams`, `teams_with_server`. teams:read, own school
* POST `/api/team-proxmox/setup/look` — Add server, step 1: read a new team server and answer with everything setup would do. Changes nothing. Body `{"ip", "name", "team_id", "username", "password", "fingerprint", "one_login"}` (`one_login`: list what lockdown does once it is on). Answers `node`, `version`, `in_use`, `guests`, `bridge` (`missing`, free `cards`), `report`, `plan`. 409 when the server is in ForgeRange for another job
* POST `/api/team-proxmox/setup/add` — "Just add it": `{"ip", "name", "team_id"}` puts it in the Range Inventory. Never contacts the server
* POST `/api/team-proxmox/setup/start` — as `look` plus `bridge_card`: adds the server, makes `vmbr1` on that card, and makes ForgeRange's own API token, which can read and take snapshots (`forgerange@pve!team`). Answers `asset_id`, `done`, `error`. The page then calls `one-login` and `lock` below, with the plan `look` gave
* POST `/api/team-proxmox/setup/downloads` — as `look` plus `kali`: the server downloads the Ubuntu Server 24.04 installer and container template, and the Kali installer, to `local`. Runs on in Proxmox. Answers `started`, `already`, `failed`
* GET `/api/team-proxmox/servers` — the team Proxmox servers: every `hypervisor` in the Range Inventory that is given to a team or sits in the `seat` zone (`asset_id`, `name`, `address`, `team_name`, `saved_login`, `one_login`) Also `next`: `set_up`, `lock_again` (One login changed after the last lockdown), `back_up` (locked down before the backup server was ready for it), `team`, `one_login` or `ready`, from the admin log
* POST `/api/team-proxmox/servers/{asset_id}/check` — compare the server's accounts, permissions, network, VMs and storage with what lockdown expects. Only reads. Empty body: use the saved login. Body `{"username", "password", "fingerprint"}`: use that login once (never stored; 409 if the certificate changed). Answers `{"status": "done", "report"}`, or `{"status": "needs_login", "reason"}` when there is no saved login or it can't read everything. Findings have a level: `ok`, `fix`, `look` (a person should decide), `unknown` (could not be read); `by_hand` marks the ones lockdown doesn't fix. A done check also has `plan`: `key`, `steps` (every change lockdown would make), `by_hand`, `blocked`
* POST `/api/team-proxmox/servers/{asset_id}/lock` — make the changes the plan listed. Body `{"username", "password", "fingerprint", "plan"}`: a staff login typed for this (never stored) and the plan's `key`; 409 when the server or team changed since. Stops at the first failure and is safe to run again. Answers `done`, `failed`, `error`, `not_run`, `passwords` (new accounts, shown once, never stored) and a fresh `report`. Never stops, moves or deletes a VM; turns accounts off, never deletes them. With a backup server that is `teams_ready`, the last changes connect it: a namespace `teams/<name>-<id>` and a token that can only use that one, the storage `range-backups` (staff only) and the nightly job `range-nightly`
* POST `/api/team-proxmox/servers/{asset_id}/one-login` — let the team's students sign in to this server through ForgeRange. Body `{"username", "password", "fingerprint", "site", "ssh_fingerprint"}`: a staff login used once, and ForgeRange's own `https://` address. With the confirmed `ssh_fingerprint` and `root@pam`, a failed test makes ForgeRange put the range root certificate on the server over SSH and test again. Adds the OpenID Connect realm `forgerange` and has the server test it; when the test fails it is taken off again and the answer has `error` and the `command` that makes the server trust the range root. `/one-login/off` removes it. Run check and lock after either one: that gives the students their rights. When on, Proxmox (8.4 or newer) makes `name@forgerange` at the student's first sign-in, in the group `students-forgerange`, so a new team member needs no second lockdown; an older Proxmox gets its accounts from lockdown. When off, lockdown makes `name@pve` with a password

Flag helper (`app/routes/flag_helper.py`, rules in `app/services/flag_files.py`, migration `045_flag_helper.sql`, the program itself in `deploy/flag-helper/`). A small service on a team's Proxmox server that writes event flags into its VMs and containers. It always calls ForgeRange, never the other way round.

* POST `/api/team-proxmox/servers/{asset_id}/flag-helper` — install or update it over SSH. Body `{"password", "ssh_fingerprint", "site"}`: root's password, used once and never stored, the confirmed SSH host key, and ForgeRange's own `https://` address. Answers `installed`, `error`. Platform admin only
* POST `/api/flag-helper/work` — the helper asks what to write, every 30 seconds, and sends the names of its boxes. `Authorization: Bearer` with the helper's own key; only its hash is stored
* POST `/api/flag-helper/report` — what the helper found and wrote on one box. Same key

The backup way (`app/services/box_flags.py`, migration `046_box_flags.sql`): a box that ran `dw-register` fetches its own flags when the helper can't write them, or when it isn't on Proxmox. The program on the box is `dw-flags` in the range package `direwolf-register`. HTTPS only.

* POST `/api/box-key` — `dw-register` asks for the box's own key. Body `{"machine_id", "hostname"}`, plus the old key as `Authorization: Bearer` if there is one. While the box holds flags in an event it needs the old key, or a reset by the white cell. Only the key's hash is stored
* POST `/api/box-flags/work` — which flags this box has to look after itself right now, usually none. `Authorization: Bearer` with the box's key
* POST `/api/box-flags/report` — what the box found and wrote. Same key

One login (`app/routes/proxmox_signin.py`, migration `042_proxmox_signin.sql`). ForgeRange is a separate OpenID Connect provider for each server, with its own secret and signing key. Players on the server's team get in, and staff through Open as instructor; no password is passed on.

* GET `/api/staff-servers` — the range's own servers for one login: practice, infrastructure (grey) and red Proxmox servers that belong to no team, and the backup server (`id` `backup`). Platform admin only, like the two below
* POST `/api/staff-servers/{server_id}/one-login` (`/one-login/off`) — same body and answer as the team servers' one login. A Proxmox server (8.4 or newer) gets the group `instructors-forgerange` with every VM and no server settings. The backup server gets an account for each platform admin (look at and download backups), because it can't take a group from a sign-in
* GET `/api/proxmox-signin/open/{asset_id}` — the link in My team and the guides: starts the sign-in, or falls back to the server's own login page
* POST `/api/proxmox-signin/instructor/{asset_id}` `{password, code}` — Open as instructor, for a platform admin or staff who may change the server's team. Checks the ForgeRange password again, logs it, and answers `{url}`, good in this browser for two minutes. They land in the group `instructors-forgerange`: every VM and container, no server settings. 409 when lockdown has not made that group yet. Needs Proxmox 8.4 or newer
* GET `/api/proxmox-signin/{client_id}/.well-known/openid-configuration`, `/keys`, `/authorize`, `/userinfo`, POST `/token` — the protocol. Codes work once, for 60 seconds, with PKCE (S256) required

## 5g. Range operations: Running now and Logs

Platform admin only (`app/routes/operations.py`). Admin actions are written to `admin_events` (migration 028); no password or token secret ever goes there.

* GET `/api/operations/running` — every practice lab and range session not over yet (handle, lab, level, state, server, bridge, machine VMIDs, `expires_at`), each server's lab count against `max_labs`, and `queued_labs`. CPU, memory and disk per server come from GET `/api/infrastructure/nodes/{id}/host`
* POST `/api/operations/labs/{run_id}/stop` — a teacher stops a lab (stop reason `admin`); 409 when it is already over
* POST `/api/operations/labs/{run_id}/extend` — 30 more minutes; unlike the student's own button, any number of times
* POST `/api/operations/servers/{node_id}/stop-labs` — stop every lab on one server → `{stopped}`
* POST `/api/operations/labs/{run_id}/console` — the teacher's own Kali console (one-time `ws_path` + VNC `password`); WS `/api/operations/labs/{run_id}/console/socket?ticket=` relays it. The student's screen stays connected
* GET `/api/operations/log` — query `hours` (default 24), `kind` (lab, session, admin), `server`, `handle`, `failed`, `format` (json, csv). Lab runs (one line each, with how it ended and the real failure reason), the range session timeline and admin actions, newest first, at most 1000. CSV cells that start with = + - @ get a leading '

## 5e. Learn: Content library, flash cards, progress

Browser activities from the learn repo (`FORGERANGE_LEARN_REPO`, default
`direwolfsecurity/learn`), flash cards first. Packs are server-wide. A
teacher previews a release (or an uploaded release zip) and loads chosen
packs; loading a newer version replaces the pack in place, hiding it keeps
progress. Students redo a pack as often as they like: every try is kept,
score = cards known out of all cards, done = every card answered.
Pictures are saved under `uploads/learn/<pack>/<version>/` (PNG, JPEG and
WebP only). Migration `020_learn_content.sql`.

Credits (migration `022_learn_pack_publisher.sql`): a pack's `publisher`, `authors`, `license`,
`released` (date) and `changes` (`[{version, date, notes}]`, newest first) come from its pack.json.
They are optional, so older releases still load (with empty values). Packs, library rows and
preview rows carry them; a preview row's `changes` are only those newer than the loaded version.

**Authorization**

* library: `content:read` to see it, `content:write` to check, upload, load, hide (instructors, admins)
* packs and attempts: anyone signed in; an attempt is only its owner's
* progress: `teams:read` in the school (a class from another school is 404)

**Endpoints**

* GET `/api/learn/library` — every loaded pack (hidden ones too) with students and tries; `can_manage`
* GET `/api/learn/library/sources` — the repos packs can come from: the built-in ones (`FORGERANGE_LEARN_REPO`, then `FORGERANGE_LABS_REPO`) first, then added ones
* POST `/api/learn/library/sources` — `{repo}` (`owner/name` or a github.com URL): add a public GitHub repo (`content:write`)
* DELETE `/api/learn/library/sources/{owner}/{name}` — remove an added repo; packs loaded from it stay
* GET `/api/learn/library/releases` — a source's tags, plus main and its other branches. Query `repo=owner/name`; the default repo if left out
* POST `/api/learn/library/check` — `{ref, repo?}` (`tags/v0.1.0` or `heads/main`): download and preview. A pack id already loaded from another repo shows as `elsewhere` and can't be loaded from this one
* POST `/api/learn/library/upload` — multipart `file` (a release zip): the same preview, offline
* POST `/api/learn/library/load` — `{token, source, source_ref, keys}`: load the chosen packs from a preview
* PUT `/api/learn/library/{pack_id}` — `{active}`: hide from students or show again
* GET `/api/learn/packs` — active packs with my tries, best, latest, done, open try (and how far it is: `open_seen` of `open_total`) and `last_played_at`; each pack has `added_at` (first loaded, for "New") and `updated_at` (last loaded)
* GET `/api/learn/packs/{pack_id}` — one pack with its cards
* POST `/api/learn/packs/{pack_id}/attempts` — start a new try
* GET `/api/learn/attempts/{attempt_id}` — my try
* PUT `/api/learn/attempts/{attempt_id}` — `{answers: {card_id: "known" | "again"}}`, merged; 409 once done
* GET `/api/learn/progress` — students (of `class_id`, or the school's players) x active packs

**PCAP exercises** (pack type `pcap`, migration `021_learn_pcap_exercises.sql`;
design `docs/design/pcap_exercises.md`). A try gets a secret seed; its
capture and answers are made again from it, so every try has a new capture.
Answers stay on the server until a question closes. 2 tries per question;
full points first time with no hint, half after a hint or a second try.

* GET `/api/learn/attempts/{attempt_id}/exercise` — questions filled in from my capture; closed ones with answer, explanation and where (frame, field, filter, bytes)
* GET `/api/learn/attempts/{attempt_id}/capture.pcap` — my capture (`application/vnd.tcpdump.pcap`)
* POST `/api/learn/attempts/{attempt_id}/hint` — `{question_id}`: show its hint
* POST `/api/learn/attempts/{attempt_id}/answer` — `{question_id, answer}`: `{right, message, exercise}`; 422 if the answer is the wrong shape (no try used), 409 once closed

Network map exercises (pack type `netmap`, migration 023; a try gets a secret seed, so a read map has new addresses every try):

* GET `/api/learn/attempts/{attempt_id}/map` — the map (zones, devices with printed addresses, cables), then questions (read) or goals, my board and checks (build); answers only once a question closes, a working build only once the try is done
* POST `/api/learn/attempts/{attempt_id}/map/hint` — `{question_id}` (a question or a goal): show its hint (half points)
* POST `/api/learn/attempts/{attempt_id}/map/answer` — read maps: `{question_id, answer}` (a device answer is the device id): `{right, message, exercise}`; 422 wrong shape (no try used), 409 once closed
* PUT `/api/learn/attempts/{attempt_id}/map/board` — build maps: `{at: {part: [col, row]}, links: [[a, b]]}`, kept without using a check; 422 if it can't be read
* POST `/api/learn/attempts/{attempt_id}/map/check` — build maps: the same body; uses one check and marks every goal; 409 once done
* 409 on all four if the pack or ForgeRange's scenario changed since the try started

## 5d. Framework catalogs (MITRE) and the Sync button

The MITRE catalogs, by MITRE's own IDs: ATT&CK (Enterprise, Mobile, ICS:
techniques, tactics, mitigations, detection strategies, analytics, data
components, groups, software, campaigns), D3FEND, CAR, Engage, ATLAS,
CAPEC and CWE. A reference is `<key>:<id>`, like `attack:T1046` or
`cwe:CWE-79` (the same form learning packs use). Migration
`019_framework_catalogs.sql`; one `frameworks` row per catalog.

A sync is two steps: check (fetch online, or read uploaded files) logs
what would change and keeps the parsed catalog in a work file; apply loads
it. Items are never deleted: one that leaves the catalog stays with
`in_latest = false`. Links (mitigates, detects, uses = procedure examples,
maps-to another catalog ...) are rebuilt on every apply.

**Authorization**

* browse, look up, history: `content:read`
* check and apply: `frameworks:sync` (admin, super admin). The catalogs are server-wide.

**Endpoints**

* GET `/api/frameworks/catalogs` — each catalog: loaded version, counts by kind, open check, last failure; `can_sync`
* POST `/api/frameworks/catalogs/{key}/check` — fetch the newest release from MITRE; returns the check and its summary
* POST `/api/frameworks/catalogs/{key}/upload` — multipart `files` (or one zip): the same check, offline
* POST `/api/frameworks/syncs/{sync_id}/apply` — load a check (409 if it was replaced or already applied)
* GET `/api/frameworks/syncs` — history (`?key=` for one catalog)
* GET `/api/frameworks/catalogs/{key}/items` — search (`q`, `kind`, `include_retired`, `limit`, `offset`)
* GET `/api/frameworks/catalogs/{key}/items/{external_id}` — one item with its links both ways
* GET `/api/frameworks/lookup` — which references are loaded (`refs=attack:T1046,cwe:CWE-79`)

## 5c. Classes

School (org) -> class -> team -> player. A class has a name, start and end
dates (for reports and current/past lists; they never lock anyone out) and
notes. A student may be in several classes; a team is in at most one
(`teams.class_id`). Migration `018_classes.sql`.

**Authorization**

* list and read: `teams:read` in the class's school (platform admin: any)
* create: `teams:write` in the school; the maker becomes its instructor
* change, members, teams, delete: platform admin, or an instructor assigned to the class (`can_manage` in every response)

**Endpoints**

* GET `/api/classes` — the school's classes, current first
* POST `/api/classes` — `{name, start_date, end_date, notes, org_id?}`
* GET `/api/classes/{class_id}` — with instructors, students and teams
* PUT `/api/classes/{class_id}` — partial update
* DELETE `/api/classes/{class_id}` — the class only; its teams leave it
* GET `/api/classes/{class_id}/candidates` — the school's people and teams, for pickers
* PUT `/api/classes/{class_id}/members` — `{students, instructors}`, the whole membership (an instructor can't remove themselves)
* PUT `/api/classes/{class_id}/teams` — `{team_ids}`, the whole set; taking a team from another class needs the right to change that class. Every player on those teams becomes a student of the class (people already in it stay as they are); taking a team out keeps its players. A player who later joins a team in a class, by hand or by roster import, joins the class too
* GET `/api/me/classes` — the caller's own classes
* Roster import (`POST /api/users/roster`) takes an optional `class` column naming an existing class.

## 5b. Team equipment, roster and first login

Range devices are given to teams; ForgeRange then writes rangeplay's
`teams.csv` (one `team,seat` per line, team names lowercased with anything
outside `a-z0-9_` turned into `_`). A device belongs to at most one team.
Players are aliases only: a roster import makes logins with a one-time
setup code, and the player must choose a password before anything else
works (`users.must_change_password`). Migration `016_team_equipment_first_login.sql`.

**Authorization**

* team equipment: `teams:read` / `teams:write` in the team's org (platform admin: any)
* roster and setup codes: `directory:write` in the org (platform admin: any)
* `/api/me/*`: the signed-in user

**Endpoints**

* GET `/api/teams/{team_id}/equipment` — the team's devices
* PUT `/api/teams/{team_id}/equipment` — `{asset_ids}`; replaces the set, moves devices off other teams of the same org, 409 if another org holds one
* PUT `/api/teams/{team_id}/equipment/{asset_id}/host` — `{host}`: which of the team's Proxmox hosts a VM/container runs on (null = not known)
* GET `/api/teams/{team_id}/live` — team members or team readers: is each device (ping/TCP) and each TCP service (connect) answering; cached a minute per address
* The equipment list splits into hardware and servers (`is_server`: kind vm/container) and carries `runs_on` (host, else the team's only Proxmox host, `runs_on_guessed`), `services`, `added_by`, and for self-registered boxes `marker` and `last_check_in`
* GET `/api/range/equipment` — every device that can be given out (not retired), with its team; another org's team shows as "(taken)"
* GET `/api/range/teams.csv` — rangeplay's teams.csv for the org (platform admin: all)
* POST `/api/users/roster` — `{csv, apply, org_id?}`, columns `alias,team,role`; preview unless `apply`; any error row blocks the apply; missing teams are created; each new login's setup code is returned once
* POST `/api/users/{user_id}/setup-code` — a new one-time code (sets `must_change_password`)
* GET `/api/me/teams` — my teams, their members and equipment
* PUT `/api/me/password` — `{current_password, new_password}`; clears `must_change_password`

While `must_change_password` is set, every other authenticated request gets
403 except GET `/api/me`, GET `/api/me/capabilities`, PUT `/api/me/password`
and DELETE `/api/logout`.

---

## 6. Events / Experiences

**Base route:** `/api/events`

**Authorization**

* `event:read`
* `event:manage`

---

## 7. Targets

**Base route:** `/api/targets`

Targets represent **instrumented assets** used to generate observable evidence.

* Targets are interchangeable instruments
* Targets do not represent skills
* Targets may be cyber, OT, or hybrid

---

## 8. Frameworks

**Domain:** `frameworks`

Frameworks are **interpretive models** used to contextualize anchors and evidence.

Frameworks:

* do **not** generate evidence
* do **not** score learners
* do **not** override observed reality

### Persistence

Frameworks are persisted in the `frameworks` table with the following properties:

* `id` (uuid, primary key)
* `key` (text, unique, stable identifier)
* `name` (text)
* `type` (text, constrained)
* `version` (text, optional)
* `source_uri` (text, optional)
* `metadata_json` (jsonb)
* `created_at` (timestamp)

### Framework Types (DB-level Constraint)

`frameworks.type` is constrained to:

* `mitre`
* `pps`
* `research`
* `fictional`
* `custom`

### Relationship to Anchors

Frameworks are **bound to anchors**, not directly to experiences.

```text
anchors.framework_id → frameworks.id
ON DELETE SET NULL
```

* Each anchor may reference one framework
* Anchors without frameworks are permitted but may affect validation

### Role in Validation

* Framework presence is evaluated **indirectly** via anchors
* The Frameworks facet is satisfied iff ≥ 1 anchor references a framework
* Absence is an **epistemic blocker** preventing entry into `Measurable`

---

## 9. Anchors

**Base route:** `/api/anchors`

Anchors represent **observable truth assertions**.

Anchors are the **sole mechanism** by which:

* evidence becomes interpretable
* frameworks contextualize behavior
* dimensions bind to reality

Anchors are **not flags**, **not scores**, and **not judgments**.

### Persistence

Anchors are persisted in the `anchors` table.

Key properties:

* Experience-scoped (`experience_id`)
* Author-defined stable `key`
* Human-readable `name` and `description`
* Optional framework binding (`framework_id`)
* Optional dimension binding (`dimension_key`)
* Enable/disable support (`enabled`)
* Declarative assertion semantics (`assertion_semantics` jsonb)

Uniqueness:

```text
(experience_id, key)
```

### Anchor Rules

Anchors are qualified by **deterministic rules**, persisted in `anchor_rules`.

Rules:

* are anchor-scoped
* declaratively match evidence using:

  * verb IRI
  * object IRI prefix
* may optionally bind to a specific target instance
* are deterministic and stateless

Each anchor must have ≥ 1 rule to be valid for measurability.

### Anchor Context Requirements

Anchor applicability is constrained by **explicit context requirements**, persisted in `anchor_context_requirements`.

A requirement is `(anchor, skill, Dreyfus level)` (`novice` → `expert`). Credit at a level
needs a session **played at that level or higher**; the level a session ran at is recorded
on the session when it starts and frozen onto each award (`experience_sessions.dreyfus_level`,
`anchor_awards.context_json`). The level resolves to a deployed instruction level and
environment complexity defined by the experience's difficulty profile. See
`docs/design/difficulty_and_perspective.md`. (The former free-text
`min_instruction_scaffolding` / `min_environment_ambiguity` columns are deprecated.)

### Anchor Award Proposals

Evidence may generate **candidate anchor assertions**, persisted in `anchor_award_proposals`.

Proposals:

* are evidence-driven
* may reference multiple candidate anchors
* require explicit resolution
* may resolve to a specific anchor or be rejected

Proposals preserve epistemic uncertainty and mediation.

### Anchor Awards

Final anchor assertions are persisted in `anchor_awards`.

Awards:

* are participant-scoped
* are idempotent per (anchor, participant)
* are timestamped
* may reference evidence
* preserve contextual state at assertion time

Anchor awards represent **facts**, not scores.

---

## 9b. Event objectives

Flags and questions players answer during a defense event. White cell routes need `event:manage`; player routes need
team membership. Every answer is logged, right or wrong. Rules live in `app/services/objectives.py`.
A flag with `asset_id`, `vmid` and `place` (`user` or `root`) is written to that box by the flag helper and changes
during the event. With `asset_id` of a registered box and no `vmid`, that box fetches it itself. Without them someone
puts it there by hand. `box-key/reset` lets a box ask for a key for 30 minutes (its first one too) and ends the one it has. `flag-alerts` lists flags that were deleted or changed
on a box and put back. `sharing` lists the teams whose flags line up (`app/services/sharing.py`): clues only, no points change.

Kind `blue` (`app/services/blue_questions.py`, migration `047_blue_questions.sql`) is a question every blue team answers
about its own network: open from set-up, full points for every team, three different wrong tries, no cost to anyone.
`team_answers` holds the teams whose right answer differs. `suggested-questions` offers ones the inventory can answer.

```http
GET    /api/events/{event_id}/defense/objectives
POST   /api/events/{event_id}/defense/objectives
PUT    /api/events/{event_id}/defense/objectives/{objective_id}
DELETE /api/events/{event_id}/defense/objectives/{objective_id}
POST   /api/events/{event_id}/defense/objectives/{objective_id}/new-flag
POST   /api/events/{event_id}/defense/objectives/{objective_id}/box-key/reset
GET    /api/events/{event_id}/defense/flag-servers
GET    /api/events/{event_id}/defense/flag-alerts
GET    /api/events/{event_id}/defense/submissions
GET    /api/events/{event_id}/defense/sharing
GET    /api/events/{event_id}/defense/suggested-questions
GET    /api/events/{event_id}/defense/my-objectives/{team_id}
POST   /api/events/{event_id}/defense/submit
```

---

## 10. Schemas

All response models are defined in `/app/schemas/*`.

Notes:

* Not all persisted domains are exposed as standalone CRUD APIs
* Some domains are surfaced indirectly through read-side or policy endpoints

---

## 11. Canonical Notes

* All endpoints except `/api/login` require authentication
* Authorization is capability-based
* Anchors are epistemic, not operational
* Evidence is never overridden by interpretation
* This document is **authoritative and enforceable**
