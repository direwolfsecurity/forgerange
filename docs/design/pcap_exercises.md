# PCAP exercises (Learn)

Status 2026-12-04: **first slice built**: the `arp` scenario, pack type `pcap`
in the Content library, the student player, scoring. **Recipes** added the
same day: a pack can describe its own traffic as data (see "Recipes"). Content lives in the
learn repo (`packs/pcap/pcap-arp-basics`, `packs/pcap/pcap-arp-spoofing`; authoring
guide `PCAP-AUTHORING.md` there). Migration `021_learn_pcap_exercises.sql`.

## What it is

A Learn activity: download a packet capture, open it in Wireshark, answer
questions about it. ForgeRange makes a **new capture for every try** of every
student, so answers can't be shared and a retry can't be memorized. Each
question has 2 tries and an optional hint; when it closes, the student sees
the answer, an explanation, and where it is (frame, Wireshark field, display
filter, the frame's bytes with the answer marked).

## Who writes what

| Part | Where | Who |
|---|---|---|
| Scenario: code that builds one kind of traffic and lists its options and facts | `app/services/learn/pcap/<name>.py` | ForgeRange developers (reviewed code) |
| Exercise: scenario + options + question templates, hints, explanations | learn repo `packs/pcap/<id>/exercise.json` | Teachers, or a teacher's AI tool |
| Or a recipe: the pack's own traffic as data (`traffic`: hosts, values, steps, facts) | the same exercise.json | Teachers, or a teacher's AI tool |
| Scenario list + recipe reference for authors | learn repo `schema/pcap-scenarios.json`, made by `scripts/pcap_exercise.py manifest` | Copied over when the engine changes |
| The engine itself, for authors to try packs | learn repo `tools/pcapkit/`, made by `scripts/pcap_exercise.py export-kit` | Copied over when the engine changes |

Nothing from a content zip ever runs on the server: an exercise names a
scenario ForgeRange has, or a recipe that only picks from fixed blocks
inside fixed limits. Outside authors write no code, and the server stays
safe.

## A scenario

`Scenario` in `scenarios.py`: key, version, options (int with limits or
bool), facts, and `build(rng, options) -> (frames, facts)`.

- **Facts** are every value a question may use: kind (`mac`, `ip`,
  `number`, `text`), an example, `needs` (a bool option that must be on),
  `choices` (a fixed list: shown as multiple choice), `located` (points at
  one frame and field).
- A **Fact** for one try: value, frame number, Wireshark field name, filter.
- Frames come from `trace.py`: each frame keeps its bytes **and** its fields
  (name, offset, length, shown value), which is what "show me where" uses.
  The file is written by `app/services/pcap_writer.py` (stdlib only, shared
  with the lab renderer, PR #11; no Scapy because of GPL-2.0).
- `version`: bump it whenever the same seed would make a different capture.
  Tries started under the old version get a 409 ("start a new try").

The `arp` scenario's facts are checked against Wireshark itself in
`app/tests/learn/test_pcap_engine.py` (runs when `tshark` is installed).

## Recipes

`recipe.py` (blocks in `layers.py` and `protocols.py`, word lists in
`words.py`). A recipe is wrapped as a `Scenario` (key `recipe`, tag
`recipe@1`), so the player, scoring and routes don't care which kind a pack
uses.

- **Hosts**: local (random IP in the network, MAC from a vendor OUI, TTL
  from `os`) or `internet` (RFC 5737 address, frames via the gateway, TTL
  minus `hops`). A Cisco `gateway` is always there.
- **Values**: pick, words, number, text, base64, hex; rolled per try.
  Templates are `{value}`, `{host.ip|mac|vendor|name|os|ttl|hops}`, `{n}`.
- **Steps**: arp, ping, traceroute, udp, tcp (handshake/refused/filtered,
  messages, fin/rst close), http, dns, dhcp, tls (1.2 hello, app data),
  noise. `repeat`, `gap_ms`. Every frame gets a label `step.name`
  (`login.request`, `scan#3.rst`); `marks` name pieces of a text payload
  with Wireshark fields, so FTP, Telnet and friends need no new code.
- **Facts**: frame + field (a given value must really be in that field),
  plain value, frame_number, count (step / label / protocol).
- **Limits**: 40 hosts, 60 values, 80 steps, repeat 30, 80 facts, 3000
  frames, 1400-byte messages. One try builds in a few milliseconds.
- **On load**: shape checks, then 8 sample captures (every step and fact
  must work), then the giveaway check. A try whose seed still fails gets a
  409 asking for a new try.
- Every field every block writes is checked against tshark, with
  checksums on, in `app/tests/learn/test_pcap_recipe.py`.
- The package is standard library only and imports nothing from the rest
  of ForgeRange (a test checks this), so `export-kit` can copy it to the
  learn repo, where `tools/validate.py --show <pack> --seed N --out x.pcap`
  runs real tries.

## A try

- Start: `POST /api/learn/packs/{id}/attempts` gives a pcap try a random
  63-bit **seed** (never sent to the browser) and records `generator`
  (`arp@1`). No file and no answers are stored: the capture, facts and
  answers are made again from the seed on each request (milliseconds).
- `learn_attempts.answers` holds the student's own answers per question:
  `{state: open|right|wrong, tries, hint, given, points}`. `total`, `seen`
  (closed), `known` (right), `score` (% of points), `done` (all closed) feed
  the same progress grid as flash cards.
- Points: right on try 1 with no hint = full; after a hint or on try 2 =
  half; out of tries = 0. An answer of the wrong shape ("banana" for a MAC)
  is a 422 and uses no try.
- Open questions never send their answer. A closed question sends its
  answer, explanation and where. The full packet list is sent once the try is done.
- Loading a new pack version: open tries get 409 and the player offers a new try.

## Checks on load

`packs.py` -> `pcap/exercise.py check_exercise`: known scenario, options in
limits, every `{fact}` real and available, `answer` a real fact, the answer's
fact never in `ask` or `hint`, and 8 sample captures to refuse a question
whose `ask` or `hint` shows the answer through another fact. The learn repo's
`tools/pcap.py` runs the same rules (minus the sample captures) in CI.

## Next

- Recipe blocks: IPv6, TCP segmentation for big messages, DNS record types
  other than A, SMB, TLS certificates, VLAN tags.
- A class view of which questions students miss most.
- Maybe: timing facts (reply delay) with a tolerance.
