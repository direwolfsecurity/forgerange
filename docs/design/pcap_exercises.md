# PCAP exercises (Learn)

Status 2026-12-04: **first slice built**: the `arp` scenario, pack type `pcap`
in the Content library, the student player, scoring. Content lives in the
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
| Scenario list for authors | learn repo `schema/pcap-scenarios.json`, made by `scripts/pcap_exercise.py manifest` | Copied over when a scenario changes |

Nothing from a content zip ever runs on the server: an exercise can only
name a scenario ForgeRange has. That keeps outside authors code-free and the
server safe, at the cost that a new kind of traffic needs a ForgeRange PR.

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

- Scenarios: TCP handshake (flags, seq/ack, ports), UDP and DNS, ICMP
  (ping, TTL, traceroute), HTTP (with the lab renderer's basic-auth capture).
- A class view of which questions students miss most.
- Maybe: timing facts (reply delay) with a tolerance.
