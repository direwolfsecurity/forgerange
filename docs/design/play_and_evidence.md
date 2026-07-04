# ForgeRange — Play & Evidence Design

Design record. Commit to `docs/design/play_and_evidence.md`. This supersedes the
standalone evidence-model draft and is the spec the play-backend build works from,
and the reference the authoring and scoring surfaces align to. It captures closed
design decisions, not final code.

---

## 1. Thesis

Standard CTF scoring records the flag and the clock and is structurally blind to
*how*. Two players capture the same flag, no hints, in five minutes — identical in
every scoreboard on earth. But one did it with 5K of traffic between Kali and the
target, one with 100M, and a third with **0 bytes on the wire** (an out-of-band
path — or a shared flag). Same score, three different stories, and the stories are
the learning signal.

ForgeRange treats every signal as a **descriptor of how a challenge was solved,
not a score**. Less traffic is not better than more; 0 bytes is an anomaly worth
flagging, not a win. Evidence characterizes the solve; a human or rubric
interprets it in context. Measuring behavior and judging it stay separate — that
separation is what makes it credible.

---

## 2. Play backend architecture

### 2.1 One provisioning path
`runtime/` (session-oriented, proven end-to-end in the March run, evidence-capable)
is the future. `app/orchestrator/` (target-instance-oriented, HTTP-wired but
evidence-incapable — no sensor, no mirror) is retired along with its
`/api/provision/instances/{id}` route. A new route drives the `runtime/` flow.
Don't build toward two systems.

### 2.2 Access primitive: qemu-ga in-guest, Proxmox API host-side
Split operations by where they run:
- **In-guest** (configure/start Zeek, place and rotate flags, pull evidence) →
  the QEMU Guest Agent over the virtio channel. No SSH, no per-box keys, no
  `sshpass`, invisible to the in-game network. Already in use for IP discovery.
- **Host-side** (clone, start, tc traffic-mirror, bridge setup) → Proxmox API and
  host operations, **de-hardcoded** to the dynamically discovered node (not a
  literal `pve18`).

Agent limits to design against: `file-read` caps at **16 MiB** (truncates past
that); `file-write` caps at **~60k** (plenty for a flag); `exec` runs directly,
**not in a shell** (invoke `/bin/bash -c` for redirection) and takes the command
as an **array of strings** on PVE 8+.

This move retires the Zeek SSH path (a known failed experiment) and with it most
of the hardcoded-plaintext-credential problem. Residual: the reset script's DB
password, folded into the de-hardcode pass.

### 2.3 Session lifecycle: one active, archive the rest
Replace the full `UNIQUE(participant_id)` on `experience_sessions` with a
**partial unique index on active state** — at most one running session per
participant, unlimited completed history. Repeat play works with no manual DB
surgery. Completed sessions are **archived, never deleted** — their evidence is
the longitudinal data the LRS spirals through.

### 2.4 Teardown: capture-then-teardown
Ordering is non-negotiable: pull the final solve profile via agent **before**
destroying the sensor, or the evidence the system exists to collect is lost.
- **Normal end:** capture → mark terminated → destroy VMs + remove mirrors + free
  bridges/IPs → keep the session record and emitted evidence.
- **Failure:** same cleanup, mark error.
- **Triggers:** participant or instructor ends the session, plus a **TTL /
  idle-timeout safety net**.
- **Reconciler:** a background sweep that finds orphaned VMs/allocations from
  crashes and cleans them (the audit proved failures currently orphan real infra).

### 2.5 Flags: written and rotated post-clone
Clone a generic target, then agent-`file-write` the per-session unique flag —
unique per session without per-student templates. Rotating a flag on capture is
the same primitive (anti-sharing). The local DB tracks the current flag value per
session/target so a rotated flag still validates.

---

## 3. Content / config model (the scale win)

### 3.1 Difficulty is transforms, not artifacts
The `/config` JSON is not plumbing config — it's the **content library**, the
reusable difficulty vocabulary. The two Dreyfus axes are **generators**, not
authored content:
- **target/environment transform** — mutate a base at provision (default service
  on default port for novice; non-standard port + banner change + distractor
  hosts + firewall for advanced).
- **instruction detail** — step-by-step (novice) ↔ "get the flag" (advanced),
  from descriptors, not hand-written per level.

A teacher picks "Port Scanning · Novice" and the environment composes itself: base
template + novice transform set + novice instruction set, parsed from JSON at
provision. The old five-targets-plus-five-lab-documents collapses into one base
template and one parameterized descriptor. You author the skill and its difficulty
dimensions once; provisioning generates every point on the difficulty surface.

### 3.2 Fidelity spectrum, not two systems
Where a hand-built image is needed is a **fidelity threshold, not a difficulty
threshold**:
- **Config-level reality** (ports, banners, service config, misconfigurations set
  post-clone) → **generates** on a base template.
- **Version-level reality** (this exact vulnerable build, patch state, CVE
  present-or-absent) → needs a **hand-built image**.

So the base-template library grows along the **CVE/CVSS axis specifically**, and
everything pedagogical stays generative on top. Critically: the pedagogy axes ride
on *any* base — a hand-built CVE image is expensive once, then slides across its
whole difficulty surface (instruction detail + network complexity) for free.

The fast generative path and the hand-built path are the **same pipeline with
presets peeled back** — hand-authoring is editing the JSON directly (custom
transforms/topology), same descriptor format, same provisioner, same evidence
emission. Not a parallel code path.

### 3.3 Authoring↔provisioning seam
Authoring assembles an experience's infrastructure from validated profiles (base +
parameterized transforms), and provisioning instantiates it. The authored
descriptors (verb, Dreyfus framing, CVSS, OS, service version) are set here — the
same JSON that generates the environment is what the evidence layer emits as
context. Generator and descriptor are one artifact.

### 3.4 Sequencing note
The basics — port scanning, web vulns, enumeration — are the pure-generative cheap
end and the front door for most students. This is not an AI-first curriculum;
generative labs are the scaffold a student climbs before advanced/AI tooling. So
make the generative path excellent first — that's where the teaching volume is.

---

## 4. Evidence model

### 4.1 Source classes and trust levels
All land in the same anchor/xAPI sink:
1. **Network-observed (authoritative, tamper-resistant)** — Zeek, plus Modbus/
   telemetry from HO-city PLCs (no guest agent). A player who owns a target can't
   fake or suppress what the sensor saw out-of-band. Source of truth.
2. **Agent-pulled (rich, advisory on owned targets)** — qemu-ga file-read/exec.
   Rich and cheap, but on a rooted box the player could tamper with the agent, so
   evidence from owned targets is advisory. Best for control (flag rotation, env
   mutation) and evidence from boxes the player does NOT own.
3. **Beacon / economy** — phone-home registrations, token/economy events.

**Contradiction detection (free):** anchor reports *captured* but Zeek saw 0 bytes
between that host and the target → the authoritative layer and the claim disagree,
auto-flagging the out-of-band solve or shared flag. A headline capability standard
CTF can't represent.

### 4.2 Zeek surface (start here)
`conn.log` + extracted-files + `notice.log` — small enough for agent `file-read`.
Raw pcaps deferred (exceed 16 MiB, not needed to start; revisit with a virtiofs
shared-mount on the sensor only if required).

### 4.3 Two output classes
1. **Anchor signals (binary)** — verb IRI + object IRI prefix match → the existing,
   built anchor-rule matcher → anchor award. Unchanged.
2. **Solve descriptors (rich, first-class records)** — the profile of *how*: bytes,
   flows, ports, protocols, duration, timing, hints, attempts, phonehomes.
   Session/participant-linked, **queryable independently** of any anchor, so they
   can be pivoted by target, CVSS band, cohort, or any axis. This is the new,
   differentiating class.

### 4.4 xAPI mapping
| part | holds | notes |
|------|-------|-------|
| actor | pseudonymous participant; coarsened cohort (age band, experience level) | identity NEVER in the LRS |
| verb | the interaction (captured / exploited / escalated) | the anchor verb |
| object | target + inherent metadata (OS, service version, CVE, CVSS) | true for all who solve it |
| result | success, attempts, duration, hints | native xAPI fields where possible |
| context | Zeek solve profile, IDS/log signals, phonehomes, Dreyfus framing | the "how" + situational framing |

**Dreyfus** = two context axes: instruction explicitness (implicit↔explicit) ×
environment (closed/simple↔open/complex). Same CVE at different framings is a
different learning event — the axis that makes "does noise drop as environments
open up" askable.

**CVSS is role-relative, not scalar.** A single score is two difficulties pointing
opposite ways: high base + a weaponized Metasploit module is *easy for offense*
(point-click-shell) and *hard for defense* (fast, reliable, known). The descriptor
vocabulary carries CVSS **with an offense/defense orientation**, so you can ask
whether offensive noise drops as exploits get more weaponized while defensive
success drops at the *same* targets — opposite curves by role, same CVSS. Register
it role-relative from the start, not as one field on the object.

### 4.5 Descriptor vocabulary (the discipline)
Rich-by-default without a controlled vocabulary is an unqueryable swamp. Define a
**registered descriptor profile** — stable keys, types, units — so every statement
uses consistent axes: `bytes_on_wire`, `flow_count`, `ports_touched`, `protocols`,
`duration_s`, `hints_used`, `attempts`, `dreyfus_instruction`,
`dreyfus_environment`, `cvss_base`, `cvss_offense`, `cvss_defense`, `target_os`,
`service_version`, `phonehome_count`, … (registry to be filled).
- **Authored descriptors** (verb, Dreyfus framing, CVSS, OS) — set in authoring.
- **Measured descriptors** (Zeek profile, hints, attempts, phonehomes) — at play.
Authored and measured halves share one vocabulary; the authoring UI defines the
authored half.

### 4.6 Identity & privacy (minors, kept forever)
- **Pseudonymous actor** — a stable pseudonym, never raw identity. The
  pseudonym→student map lives in the **local DB behind capability control**, never
  in the LRS.
- **Population analysis** runs on pseudonyms + coarsened cohort in the LRS — no
  identity in the analytic surface. Drop the actor, spin the collective.
- **Personal spiral** requires authorization to resolve that one pseudonym.
- **Coarsen at emit** — age bands not birthdates, experience levels not
  identities. Fine/identifying detail stays local behind the gate.

### 4.7 Local DB vs LRS (the seam)
- **Local DB** — live, identified, operational: current scores, pseudonym map,
  session ownership, flag-rotation state. What the running game and instructor need
  now, with identity.
- **LRS** — immutable, pseudonymous statement stream: every anchor signal and solve
  descriptor as actor(pseudonym)/verb/object/context. Spiraled across cohorts and
  years.
- The same evidence event writes both, at different identity/trust levels.

---

## 5. Build order

Model rich now; wire sources and capabilities incrementally.
1. **Confirmation run first** — the March path is 4 months stale on unversioned
   hardware; a controlled single-session run confirms it still reproduces before
   building on `runtime/`. If it doesn't, fix that first.
2. Consolidate to `runtime/`; new provisioning route; de-hardcode node/creds.
3. Session lifecycle (partial unique index); capture-then-teardown; reconciler.
4. Evidence v1: Zeek `conn.log` profile + hints + attempts + time + authored target
   metadata (mostly already in the DB); pseudonymous xAPI emit; solve-descriptor
   records.
5. Flags via agent; flag rotation.
6. Config generative path (base + Dreyfus transforms) for the basics.
7. Extracted-files + `notice.log`, phonehomes; then IDS/service logs; SIEM modeled
   and deferred; full pcaps only if required.

---

## 6. Open items

- The full descriptor-vocabulary registry (keys/types/units), including the
  role-relative CVSS encoding.
- Descriptor grain: per-attempt-at-experience primary; per-anchor optional finer.
- Exact Dreyfus axis encoding and the transform-set schema.
- Pseudonym issuance/rotation policy.
- Where the base-template library sits vs. the generative transform engine as CVE
  coverage grows.