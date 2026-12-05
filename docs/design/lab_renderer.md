# Lab renderer

Status 2026-11-30: **first slice built** (library, one generator, example lab,
command-line renderer, tests). Not wired into the API or the frontend yet.
Decided by the user 2026-11-30: a lab renderer in core, not an LMS; PCAPs made
without Scapy.

## What it is

One lab in git becomes one copy per student:

- the student's own values (their seat address, their target's address),
- the wording for their Dreyfus instruction step (1 = the exact command,
  5 = only the outcome; see `config/difficulty/scales.json`),
- their own generated files (packet captures),
- their own flags,
- and an answer key for the teacher.

Copies differ per student, so sharing answers does not work, and a pasted
flag can be traced to the student it belongs to.

It is **not** an LMS: no courses, enrollment, due dates, gradebook,
discussions, quizzes or SCORM. Teachers keep their own LMS for those.

## A lab

A folder with two files. Example: `config/labs/pcap_basic_auth/`.

`lab.json`:

| Key | What |
|---|---|
| `schema_version`, `object_type` | `"1.0"`, `"lab"` |
| `lab_key`, `version`, `title`, `description` | Names. `lab_key` is lower case, digits and `_` |
| `flag_format` | Optional. Default `FLAG{%s}` (16 hex characters go in `%s`) |
| `variables` | Name -> where the value comes from (below) |
| `flags` | Name -> `{"description": ...}`. Used as `{flag_<name>}` in file args only |
| `files` | File name -> `{"generator": ..., "args": {...}}`. String args may use `{variables}` and `{flag_<name>}` |

Variable sources:

| `source` | Value comes from | Needs |
|---|---|---|
| `class_list` | A column of the class list (`field`, default the variable's name) | Nothing |
| `inventory` | The range inventory, for the student's seat | Range option (not wired yet) |
| `session` | The student's running session, e.g. the target VM's address | Range option (not wired yet) |
| `generated` | The student's seed: `kind` `port` (`min`/`max`), `int` (`min`/`max`), `choice` (`options`) | Nothing |

Every non-generated variable needs an `example` value. The example values
make the generic copy, which a teacher can print with no server.

`lab.md` is the handout in Markdown:

- `{name}` puts a value in. `{{` and `}}` are a literal `{` and `}`.
- A placeholder with no value is an error. A student never sees a blank `{target_ip}`.
- The handout may not use a flag; checking refuses it.
- Step blocks hold text that changes with the instruction step:

```
:::step 1-2
Run `nmap -sT {target_ip}`.
:::
:::step 3-5
Find the web server.
:::
```

Text outside a block shows at every step. Blocks do not nest.

This builds on the Dreyfus design (`difficulty_and_perspective.md`): the same
scales, and the same rule as `render_instruction()` that a missing value is an
error. The experience profile's instruction texts are one sentence per step;
a lab is a whole handout.

## Seeds and flags (`app/services/lab_seed.py`)

Every value, file and flag is a keyed hash (HMAC-SHA256) of
`(event, participant, lab_key, name)` under one server secret.

- The same student always gets the same copy, so nothing needs storing.
- Each value has its own generator, so adding a variable to a lab never
  changes the values already there.
- The lab's **version is not part of the key**: fixing a typo during an event
  must not change every flag. The answer key records the lab's content hash,
  so a report still says which version a student saw.
- `whose_flag()` finds the owner of a pasted flag. Per the anchor design, a
  flag issued to another participant never awards; it is recorded as
  evidence for the instructor.
- The secret is at least 16 bytes. The command-line renderer reads it from
  `FORGERANGE_LAB_SECRET`. It must never be in git.
- The generic copy uses a fixed, public key on purpose: its flags are not secret.

## Packet captures (`app/services/pcap_writer.py`, `pcap_generators.py`)

Written with the standard library (`struct`), not Scapy: Scapy is GPL-2.0,
which may not be allowed inside AGPL-3.0 code. Classic pcap, Ethernet,
IPv4, TCP and UDP with correct checksums, TCP sequence numbers that line up
(Wireshark's "Follow TCP Stream" works). No clock: every capture starts at
the same made-up time.

A generator is `generator(rng, args) -> GeneratedFile(content, answers)`.
Only registered generators can run (`GENERATORS`). The first one:

- `http_basic_login`: DNS lookups (decoys plus the real site), a visit that
  gets 401, then a login with HTTP Basic auth and the page behind it.
  Answers: username, password, server address and name, and `secret_text`
  (where a lab puts a flag). Args: `client_ip`, `server_net`, `dns_ip`,
  `decoys`, `secret_text`.

## Without a server

```
python scripts/render_lab.py config/labs/pcap_basic_auth --step 1 --out /tmp/lab
FORGERANGE_LAB_SECRET='...' python scripts/render_lab.py config/labs/pcap_basic_auth \
    --level novice --class-list class.csv --event lab4 --out /tmp/lab4
```

The class list has a `student` column (an alias, never a real name) and a
column per `class_list` value. Per-student mode writes `answer-key.json`
with every flag: keep it away from students and out of git.

## Next (not built)

1. Read labs from a git repo the teacher points ForgeRange at (JSON in git,
   decided 2026-11-30), instead of `config/labs/`.
2. API: a student fetches their own copy for an event; staff fetch the answer
   key; flag submission checks `flag_matches()` and records evidence
   (including another student's flag). The secret comes from `.env`.
3. Values from inventory (seat -> address) and from the session (target address).
4. More generators (DNS exfiltration, FTP login, port scan, SNMP walk).
5. A JSON builder page for teachers writing labs.
