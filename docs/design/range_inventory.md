# Range inventory (range management, step 1)

Status 2026-11-30: built (branch `claude/project-thread-vn7zs7`), migration
015 not applied anywhere yet.

## What it is

The first range-management piece of ForgeRange: one table,
`forgerange.range_assets`, that lists every device the range is built from
and how to reach it. The core switch, the edge routers, the seat firewalls,
the grey and white cell servers, the Proxmox hosts.

- Page: `/admin/range` ("Range Inventory" in the admin sidebar).
- API: `/api/range/assets` (see the API spec, section 5a).
- Who: platform admin only. The range belongs to no org.
- It describes devices. It never logs in to one, changes one, or probes one.

It is separate from `proxmox_nodes` / `proxmox_vms`, which are what the
runtime provisions. A Proxmox host can be in both: here as a described
device, there as a node ForgeRange controls.

## No passwords, by design

- The table has no password column.
- Every request schema forbids unknown fields, so `"password": ...` is a 422,
  not silently dropped. A CSV with a `password` column is refused.
- Free text (role, notes, labels, ...) is refused when it looks like
  `password: x`, `secret=x`, `token: x`, `enable secret 5 ...` or a crypt
  hash (`$1$...`). Plain sentences that mention passwords are fine.
- Login *usernames* are kept (`login_user`), because the SSH config and the
  build guides need them.

## Real addresses stay out of git

The repo will be public (AGPL). Real addresses (especially the school
networks the Firepower management interfaces sit on) live only in the
database and in a private CSV. `config/range_assets.example.csv` is the
committed format, with documentation addresses (192.0.2.x) for anything
that is not already in the public range plan. `*.local.csv` is gitignored.

## CSV import and export

- Import is by name: new names are added, known names are replaced with
  the file's values, names not in the file are left alone (no deletes).
- The page always previews first (`apply: false`). Any bad row blocks the
  whole import, and errors name the file line.
- `addresses` is one cell: `ADDRESS [vlan N] [LABEL]; ...`.
- Export writes the same format, so export, edit, import round-trips.

## Live status (built 2026-12-03)

`GET /api/range/status`, shown as the Live column. Each device with a
management address is pinged (unprivileged ICMP socket), or if that fails,
TCP-connected on 22, 443, 8006, 80. A refused connection counts as "there".
Not-deployed and retired devices are skipped. Backups come from Oxidized's
`/v1/status` by `oxidized_name`. Answers are cached 60 s. core-check (needs a
`--json` output first) and greyctl are still to come.

One address, one device: create, update and import refuse a second device
on an address that is already used.

## The original plan for live status

Each asset has three "how other tools name it" columns, so status can be
joined by name instead of guessed by IP:

| Column | Source | What it would show |
|---|---|---|
| `oxidized_name` | Oxidized facade `GET /v1/status` (range `assets/white/oxidized/docs/api.md`), token scope `config` | Last backup result and time, "late", a link to the newest diff |
| `check_name` | core-check (range `assets/white/core-check/`) | OK / DEGRADED / DOWN / PENDING per asset |
| `greyctl_name` | greyctl API (range `assets/white/control/`), token scope `exercise` | Overlay/team ownership, snapshot state |

Rules for that step, from the range design:

- URLs and tokens come from `.env` settings (for example
  `FORGERANGE_OXIDIZED_URL`, `FORGERANGE_OXIDIZED_TOKEN`), never hardcoded,
  because production ForgeRange is multi-NIC and its address is not fixed.
- The backend polls and caches; the browser never talks to those tools.
  This follows the console proxy and the frontend audit's real-time rule.
- core-check is a CLI board today. It needs a `--json` output (or a small
  HTTP wrapper) before ForgeRange can read it.
- A status read must never fail the inventory page: an unreachable tool
  shows "unknown", not an error.

## Network map (`/admin/range/map`)

An interactive map of the range, drawn from this inventory: nobody draws
it by hand. `GET /api/range/map` (`app/services/range_map.py`, pure)
joins two devices when they have an address on the same IP network.

- Addresses are /24 unless they say otherwise (`172.31.101.2/30`, or
  `prefix` in JSON). Edges and team routers list every interface address,
  so the tree reads core -> transit -> edge -> /30 link -> team router ->
  company network -> Firepower -> inside -> team Proxmox.
- A firewall's `seat_network` is its outside network. Anything else with a
  `seat_network` sits behind that firewall ("inside").
- Addresses labelled infrastructure / mgmt / management / oob, and
  management addresses that are not also in `addresses`, make management
  links. They are drawn only when asked for and never carry the layout.
- Parts the core can't reach are drawn underneath, and `notes` says so,
  as it does for a network with no router on it: the map doubles as a
  check that the inventory is complete.
- Live colours come from `GET /api/range/status` (cyan answering, red not
  answering, dashed planned or not checked; no green, design rule). A
  device behind one that is not answering is drawn faded.
- Teams come from team equipment (`team_assets`); members are shown by
  login name only. Right-click a node for its team; the team chips fade
  everything except one team's gear.
- Layout (Tim, 2026-12-13): the core in the middle, the two biggest branches
  (the edges) left and right, core networks with no router or firewall behind
  them (grey, white, uplink...) as boxes stacked above and below the core.
  Firewalls line up in one column with or without a team router in front.
  Parts not joined to the core sit in a row underneath.
- Platform admins only (decided 2026-12-11): it shows management addresses
  and what is down right now. A per-team student view can come later.
