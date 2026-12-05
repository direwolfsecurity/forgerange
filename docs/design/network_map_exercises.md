# Network map exercises (Learn)

Status 2026-12-04: **first slice built**: pack type `netmap` in the Content library, both modes
(read and build), the student player, scoring. Content lives in the learn repo
(`packs/netmap/netmap-home-network`, `netmap-team-network`, `netmap-build-dmz`; authoring guide
`NETMAP-AUTHORING.md` there). Migration `023_learn_more_pack_types.sql` (shared, byte for byte,
with the packet builder, which adds `packets` in the same file).

## What it is

A Learn activity about small networks, the size of the classroom range, a home or a small office
(edge router, firewall, DMZ, team networks), for the 11.0901 tasks on addressing (503, 504),
routing (506), devices (701, 702) and network diagrams (802, 803).

- **read**: a map of a network. Students answer questions about it by typing an address or number,
  picking a choice (zones), or clicking a device on the map. ForgeRange rolls new addresses for
  every try (team numbers, subnet sizes, host addresses), so answers can't be shared, and works
  out every answer from that try's map.
- **build**: students drag parts into zones and click two devices to cable them. Goals are rules
  of fixed kinds that ForgeRange checks (in zone, linked, plugs into a switch, only through the
  firewall ...). A few checks per try; a working answer shows when the try is done.

## Who writes what

| Part | Where | Who |
|---|---|---|
| The engine: addresses per try, facts, rule kinds, scoring | `app/services/learn/netmap/` | ForgeRange developers |
| A map: zones, values, networks, devices, cables, questions; or parts, goals, a solution | learn repo `packs/netmap/<id>/map.json` | Teachers, or a teacher's AI |
| The engine for authors to try maps | learn repo `tools/netmapkit/`, made by `scripts/netmap_exercise.py export-kit` | Copied over when the engine changes |

Nothing from a content zip runs on the server: a map is data, checked against fixed limits and
rule kinds. The package is standard library only and imports nothing from the rest of ForgeRange
(a test checks this), so export-kit can copy it.

## The engine

- `model.py`: the 12 x 8 grid, device kinds, limits, `Fact` (value, kind, display text, choices).
- `readmap.py`: shape checks for a read map; `make(settings, seed)` rolls values, then networks
  (a cidr with host bits set means "the network holding it": random subnets), then fixed
  addresses, then random ones (never taking a fixed one), then facts. Gateway: named, or the one
  router/firewall on the device's first network. DNS: the DNS device's address on the host's
  network if it has one there (a home router), else its first.
- `build.py`: shape checks for a build map, `board_problems` (can a board be read), `evaluate`
  (which goals a board meets). Rules: placed, in_zone, linked, not_linked, plugs_into, links,
  reaches, only_through, all, any (3 deep).
- `check.py`: `check_map` for the loader. Read maps: 8 sample tries; every `{fact}` and `answer`
  must exist in all of them; `ask`/`hint` must not name or show the answer (whole-token match, so
  192.168.1.1 is not "in" 192.168.1.10). Build maps: the solution meets every goal and the empty
  board does not.
- `play.py`: scoring. Read: 2 tries (1 for a two-choice question), full points on try 1 with no
  hint, half after a hint or on try 2. Build: `checks` (default 3) per try; a goal met on check 1
  with no hint = full, later or after its hint = half, not met on the last check = 0; done when
  every goal is met or the checks are used up.

## A try

- `POST /api/learn/packs/{id}/attempts` gives a netmap try a secret seed and generator `netmap@1`.
- `GET /api/learn/attempts/{id}/map`: zones, devices with their printed addresses, cables, and
  questions (read) or parts, goals, the saved board and checks (build). Open questions never send
  their answer; a closed one sends its answer (and the device id, to mark it) and explanation.
  The build's solution and explanation come only once the try is done.
- `POST .../map/hint`, `POST .../map/answer` (read), `PUT .../map/board` (build, keeps work in
  progress, no check used), `POST .../map/check` (build).
- `learn_attempts.answers`: read = `{question_id: {state, tries, hint, given, points}}`; build =
  `{board, checks, done, goals: {goal_id: {met, first, hint, points}}}`.
- A new pack version: open tries get 409 and the player offers a new try. Bump `VERSION` in
  `model.py` when the same seed would make different addresses.

## Frontend

`components/learn/NetworkMap.tsx` draws a map (zones, cables, device icons in grid cells) and is
shared by both modes. `components/learn/NetmapExercise.tsx` is the player: read mode shows the map
beside the questions ("Answer on the map" then click a device); build mode has a parts tray, drag
with plain pointer events (no library), click-click to cable, click a cable to remove it, drag back
to the tray to take a part off. The board is saved 0.8 s after each change. Zones are coloured
from the competition palette, never green or amber; right is cyan.

## Next

- Read maps: path questions ("which devices does PC-2's traffic cross to reach WEB-1?"), VLANs,
  wireless SSIDs, a routing table to fill in.
- Build maps: assigning addresses to the placed devices (checked like read answers), random parts
  lists per try.
- A class view of which questions and goals students miss most.
