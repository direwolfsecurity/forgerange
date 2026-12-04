# Packet builder (Learn)

Status 2026-12-04: first version built. Pack type `packets`, migration
`023_learn_more_pack_types.sql` (also allows `netmap`, built in another
thread; both PRs carry the same file). Content lives in the learn repo
(`packs/packets/`; authoring guide `PACKET-BUILDER-AUTHORING.md` there).

## What it is

A Learn activity for the PA CTE 11.0901 networking tasks (TCP/IP suite,
ports, addresses, OSI/TCP-IP layers). Each puzzle shows a packet (a SYN,
a ping, an ARP request, a DNS query, a UDP packet to a closed port) and
the student builds the reply, field by field: drag a value from the given
packet or the value tray into a box (or click a value then a box, or type
it), set the TCP flags, pick choices such as the ICMP type. With
`build_layers` the student also adds the layers (ARP has no IP; DNS rides
on UDP). New hosts, addresses, ports and numbers every try.

## Who writes what

| Part | Where | Who |
|---|---|---|
| Layers, fields, kinds, choices, stacks | `app/services/learn/packets/fields.py` | ForgeRange developers |
| Checks, rolling a try, grading, the student view | `app/services/learn/packets/builder.py` | ForgeRange developers |
| Puzzles: hosts, values, given packets, the reply as templates, decoys, why | learn repo `packs/packets/<id>/builder.json` | Teachers, or a teacher's AI |
| Field reference for authors | learn repo `schema/packet-builder.json`, made by `scripts/packet_builder.py reference` | copied when fields change |
| The engine, for authors' checks | learn repo `tools/packetkit/`, made by `scripts/packet_builder.py export-kit` | copied when the engine changes |

The engine is standard library only and imports nothing else from
ForgeRange (a test checks this). Nothing in a pack runs as code: templates
only fill in values, inside fixed limits (12 hosts, 40 values, 30 puzzles,
4 given packets, 12 decoys, a tray of 16).

## A try

- `POST /api/learn/packs/{id}/attempts` gives the try a secret seed and
  `generator = "packets@1"` (`SEEDED_TYPES` in `routes/learn.py`).
- `GET /api/learn/attempts/{id}/builder`: the puzzles, rolled again from
  the seed. Open puzzles never carry answers; a `build_layers` puzzle
  doesn't even say which layers. `catalog` = every layer and field.
- `POST .../builder/answer {puzzle_id, layers?, values}`: an empty box or a
  value of the wrong shape is a 422 and uses no try. A wrong try marks
  which boxes are wrong (`last.marks`), not what goes in them.
- `POST .../builder/hint {puzzle_id}`.
- Points: right on try 1 with no hint = full; after a hint or on try 2 =
  half; out of tries = 0. `learn_attempts.answers[puzzle_id]` =
  `{state, tries, hint, points, last}`; total/seen/known/score/done feed
  the same progress grid as flash cards and PCAP.
- A closed puzzle shows the right packet, Wireshark field names, a "why"
  per field and the explanation. `any` fields (a server's own starting
  sequence number) accept any valid value.
- A new pack version: open tries get 409 and the player offers a new try.

## The tray

The reply's values that are not in a given packet (TTL 64, seq + 1, a MAC
the student hasn't seen) plus the author's decoys, shuffled per try. Values
in the given packet are dragged from there instead: swapping them is the
lesson.

## Next

- Show the built reply's bytes (hex) and offer both packets as a .pcap to
  open in Wireshark (the PCAP engine's `layers.py` can build them).
- More layers: ICMP time exceeded with the quoted header, DHCP, HTTP
  request line, IPv6.
- A class view of which boxes students miss most.
