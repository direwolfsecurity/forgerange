# ForgeRange Evidence Model

Design record. Commit to `docs/design/evidence_model.md`. This is the spec the
play-backend build works from and the reference the authoring/scoring UIs align
to. It captures the design conversation, not final code.

## Thesis

Standard CTF scoring records the flag and the clock, and is structurally blind to
*how*. Two players capture the same flag, no hints, in five minutes — identical in
every scoreboard on earth. But one did it with 5K of traffic between Kali and the
target, one with 100M, and a third with **0 bytes on the wire** (an out-of-band
path — or flag sharing). Same score, three different stories, and the stories are
the learning signal.

ForgeRange treats traffic volume (and every other signal) as a **descriptor of
how a challenge was solved, not a score**. Less traffic is not better than more;
0 bytes is not a win, it's an anomaly worth flagging. Evidence characterizes the
solve; a human or rubric interprets it in context. Measuring behavior and judging
it stay separate — that separation is what makes it credible.

## Source classes and trust levels

Evidence comes from three classes, at three trust levels, all landing in the same
anchor/xAPI sink:

1. **Network-observed (authoritative, tamper-resistant).** Zeek (and Modbus/
   telemetry from the HO-city PLCs, which have no guest agent). A player who owns
   a target cannot fake or suppress what the sensor already saw out-of-band. This
   is the source of truth.
2. **Agent-pulled (rich, advisory on owned targets).** QEMU Guest Agent
   (`qemu-ga`) file-read / exec against a VM's filesystem — logs, `.bash_history`,
   dropped files. Rich and cheap, but on a box the player has rooted they could
   tamper with or kill the agent, so evidence from owned targets is advisory, not
   authoritative. Best for control (flag rotation, env mutation) and for evidence
   from boxes the player does NOT own.
3. **Beacon / economy.** Phone-home registrations and token/economy events
   (territory, C2 persistence).

### Contradiction detection (free once network evidence is first-class)
If an anchor reports *captured* but Zeek saw 0 bytes between that host and the
target, the authoritative layer and the claimed capture disagree — automatically
flagging the out-of-band solve or shared flag. Standard CTF cannot even represent
this.

## Capture mechanism (Proxmox)

Hypervisor-mediated, over the qemu-ga virtio channel (no SSH, no network path to
the guest, invisible to the in-game network). Already in use for IP discovery.
- `agent/file-read` — read guest files. **Cap: 16 MiB** (truncates + sets a flag
  past that).
- `agent/file-write` — write guest files. **Cap: ~60k** (POST limit). Plenty for
  flag rotation.
- `agent/exec` + `agent/exec-status` — run a command, poll output. Runs directly,
  **not in a shell** (no bash redirection unless you invoke `/bin/bash -c`);
  command is an **array of strings** on PVE 8+.

**Zeek surface (start here):** `conn.log` + extracted-files + `notice.log`. These
are small enough for `file-read`; raw pcaps are deferred (they exceed 16 MiB and
aren't needed to start — revisit with a virtiofs shared-mount on the sensor if
full pcaps become required).

## Two output classes

Every evidence event produces up to two distinct outputs:

1. **Anchor signals (binary).** "Did the expected interaction happen" — verb IRI +
   object IRI prefix match. Feeds the *existing, built* anchor-rule matcher →
   anchor award. Unchanged.
2. **Solve descriptors (rich, first-class).** The quantitative profile of *how* —
   bytes, flows, ports, protocols, duration, timing shape, hints, attempts,
   phonehomes. **Their own records**, session/participant-linked, queryable
   independently of any single anchor. This is the new, differentiating class.

Solve descriptors are first-class (not context buried on an anchor award) so they
can be pivoted by target, CVSS band, cohort, or any axis — independent of the
anchor that produced them.

## xAPI mapping

The descriptor set maps onto actor/verb/object cleanly:

| xAPI part | Holds | Notes |
|-----------|-------|-------|
| actor | pseudonymous participant; coarsened cohort (age band, experience level) | identity NEVER in the LRS |
| verb | the interaction (captured / exploited / escalated) | the anchor verb |
| object | the target + inherent metadata (OS, service version, CVE, CVSS) | true for all who solve it |
| result | success, attempts, duration, hints | native xAPI result fields where possible |
| context | Zeek solve profile, IDS/log signals, phonehomes, Dreyfus framing | the "how" + the situational framing |

**Dreyfus** is two context axes: instruction explicitness (implicit↔explicit) ×
environment (closed/simple↔open/complex). The same CVE at different framings is a
different learning event — this axis is what makes "does noise drop as
environments open up" askable.

## Descriptor vocabulary (the discipline that makes rich-by-default work)

Rich-by-default without a controlled vocabulary is an unqueryable swamp. Define a
**registered descriptor profile** — stable keys, types, units — so every
statement uses consistent axes and the full pivotable set is known:
`bytes_on_wire`, `flow_count`, `ports_touched`, `protocols`, `duration_s`,
`hints_used`, `attempts`, `dreyfus_instruction`, `dreyfus_environment`,
`cvss_base`, `target_os`, `service_version`, `phonehome_count`, … (to be filled
out as the registry).

- **Authored descriptors** (verb, Dreyfus framing, target CVSS/OS) are set in the
  authoring UI — this vocabulary is shared between authoring and play.
- **Measured descriptors** (Zeek profile, hints, attempts, phonehomes) are emitted
  at play.

## Identity & privacy (running on minors, kept forever)

- **Pseudonymous actor.** The xAPI actor is a stable pseudonym, never raw student
  identity. The pseudonym→student map lives in the **local DB behind capability
  control**, never in the LRS.
- **Population analysis** runs entirely on pseudonyms + coarsened cohort in the
  LRS — no identity in the analytic surface. Drop the actor and spin the
  collective by target / CVSS / cohort natively.
- **Personal spiral** ("is this student's noise dropping as they progress") is
  available only to someone authorized to resolve that one pseudonym.
- **Coarsen at emit:** age bands not birthdates, experience levels not identities.
  Fine/identifying demographics stay local behind the gate.

## Local DB vs LRS (the seam)

- **Local DB** — live, identified, operational: current scores, the pseudonym map,
  session ownership, flag-rotation state. What the running game and the instructor
  need *now*, with identity.
- **LRS** — immutable, pseudonymous statement stream: every anchor signal and
  solve descriptor as actor(pseudonym)/verb/object/context. What you spiral
  through later, across cohorts and years.
- The same evidence event writes both, at different identity/trust levels.

## Flag rotation (stateful flags)

After an anchor awards on a captured flag, the orchestrator `file-write`s a new
value into the target (anti-sharing). Flags are therefore per-session stateful —
the local DB tracks the current flag value per session/target so a rotated flag
still validates.

## Build order (model rich now, wire sources incrementally)

The model holds all sources; capture is built in stages:
1. Zeek `conn.log` profile + hints + attempts + time + authored target metadata
   (cheapest, highest-value, mostly already in the DB).
2. Extracted-files + `notice.log`, phonehomes.
3. IDS alerts, service logs.
4. SIEM (modeled, deferred).
5. Full pcaps via sensor shared-mount (only if required).

## Open items (fill as the build proceeds)

- The full descriptor-vocabulary registry (keys/types/units).
- Descriptor grain: per-attempt-at-experience is primary; per-anchor is optional
  finer detail.
- Exact Dreyfus axis encoding.
- Pseudonym issuance/rotation policy.