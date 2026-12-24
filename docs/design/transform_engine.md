# Transform engine (piece D)

Practice labs do not use this engine: see `practice_environment.md` (2026-12-24).

Status: **design, 2026-11-24. Nothing here is built.** Decisions 1-4 confirmed 2026-11-24; the spike (5) approved. Follows
`difficulty_and_perspective.md` (pieces A-C). Decided items are marked DECIDED;
PROPOSED items need a yes. Inputs from the real node (pve18, read-only, 2026-11-24)
are called out as FACTS.

## What it does

A session already records its framing (`experience_sessions.framing`, immutable):
the Dreyfus level and the ordered **transforms** it resolved to. The engine turns
those transforms into a running environment after the VMs are cloned and started,
verifies each one, and records what was actually deployed. It never re-resolves
the profile files: provisioning is driven by the recorded snapshot, so what the
report cites is exactly what was deployed.

Non-goals: building templates (piece E); evaluating or scoring anything; any
logic inside a target (targets stay dumb, see `v3/forgerange_v_3_target_model_constraints.md`).

## DECIDED (already in `play_and_evidence.md` §2.2)

In-guest control uses the **qemu guest agent**; host-side operations (clone,
start, bridges, tc mirror) use the Proxmox API. No SSH into guests, no per-box
keys. The runtime already has `guest_exec`, `wait_for_guest_exec`, `file-read`,
`wait_for_guest_agent`, and uses the agent for the IP fallback.

## FACTS from the real node

| Fact | Consequence |
|---|---|
| `ubuntu-ssh` (the target template) has **no `agent` option**; `kali-base-v3` and `zeek-bridge-ens19` do | The engine's in-guest steps cannot run on today's target. The clone needs `agent=1` set before first start, and the guest needs `qemu-guest-agent` installed. **Whether it is installed is unknown.** |
| Storages `local` (`backup,iso,vztmpl`) and `local-lvm` (`images,rootdir`) | No `snippets` content type, so cloud-init custom user-data (`cicustom`) is unavailable without a host change. Another reason to prefer the agent. |
| The Proxmox firewall is **off** (empty cluster options) | Enabling it is host-wide and can lock out management. The `firewall` transform must not depend on it. |
| `ubuntu-ssh` and `kali-base-v3` have a cloud-init drive | The existing IP path (cloud-init ipconfig) keeps working. |
| 92 GB RAM host, `max_concurrent_sessions` = 6 | Distractor hosts are real cost; see below. |

## Where it runs

```
session starts -> framing recorded (C)                        [done]
worker claims -> allocate -> clone VMs -> configure NICs/IPs -> start   [exists]
   -> wait for guest agent on every VM that has transforms     [new]
   -> engine.apply(framing.transforms, deployment)             [new]
        per transform: apply -> verify -> record event
   -> sensor bring-up + mirrors                                [exists]
   -> session running
failure anywhere -> existing teardown (clones destroyed, bridge freed) + session error with the reason
```

The engine runs **before** the learner can reach the environment, so a briefly
default-configured service is never visible to them.

## Topology and provenance (from the template's author, 2026-11-24)

- **The template is untouched since it was built.** The step that starts its service and moves
  it to 2222 was never finished, which is why the baseline has sshd masked. That step *is* the
  ssh adapter (D3), not a regression.
- **A full experience is one isolated network** holding the ssh target, the Kali participant
  and the Zeek sensor, **not addressable from the 192.168.100.0 management network**. Three
  rules follow:
  1. The agent over virtio is the only way in. ForgeRange cannot reach a guest over the
     network, so there is no SSH and no network-side verification from the host.
  2. **Every postcondition is checked in-guest** (e.g. `ss -ltn`), or observed by the
     participant/sensor, never probed from ForgeRange.
  3. Nothing can be installed at deploy time (no route out). Tools the transforms need must be
     in the template.

## Mechanisms per transform (v1 PROPOSED)

| Transform | How | Notes |
|---|---|---|
| `service_port` | **Service adapter** for the target's `service_type` (from its profile). `ssh`: write a drop-in `Port N` config, restart the service, verify with `ss -ltn`. | Other service types need their own adapter; an op with no adapter for that service type is a clear error, not a silent skip. |
| `service_banner` | Adapter. `ssh`: the pre-auth `Banner` text file. | **Fidelity limit:** the `SSH-2.0-OpenSSH_x` version string is compiled in and cannot be set by configuration; faking it is "version-level reality" and needs a hand-built image (`play_and_evidence.md` §3.2). The current profile asks for a version string at expert and must be re-expressed as banner text, or dropped, before the engine ships. |
| `firewall` | **In-guest** nftables on the target, via the agent. A later `firewall` replaces an earlier one (already enforced by the resolver). | Host-based firewalling is realistic and keeps ForgeRange away from Proxmox host networking. A separate router/firewall VM between participant and targets is a later option. |
| `add_hosts` | Clone N more VMs from the named profile with free IPs in the segment's target range, same bridge. | Real VMs: 3 distractors x 2 GB is meaningful at 6 sessions. Cheaper later options: LXC containers, or extra IPs with listeners (detectable: shared MAC). |
| `noise` | A small traffic generator started in the distractors (or the target when there are none) via the agent. | Depends on `add_hosts` unless it runs on the target itself. |

Transforms are applied in a fixed phase order regardless of list order within a
phase: hosts, then service config, then firewall, then noise. Within a phase,
list order wins (a later `service_port` replaces an earlier one), matching the
resolver.

## Verification, failure, idempotency

- **Every transform has a postcondition** checked after applying (port listening,
  rules loaded, host answering). A transform that cannot be verified is a failure.
- **Failure aborts provisioning** and goes through the existing teardown; the session
  ends `error` with the transform and reason recorded. No partial environment is
  handed to a learner.
- **Idempotent**: re-applying a transform gives the same result, so a retry after a
  transient agent error is safe.
- **Agent not ready** after a bounded wait is a distinct, clearly worded failure
  ("guest agent did not respond on VM n; is qemu-guest-agent installed in the template?").
- **Reset to baseline is free:** every session uses fresh clones of the template and
  re-applies the transforms. Nothing persists on a target between sessions.

## What gets recorded

The framing snapshot (immutable) is the **intent**. The engine appends the
**evidence that it was met** to the session timeline (`session_events`, append-only):
one event per transform (`op`, parameters, result, duration) and a final
`framing_applied` event carrying **deployed facts**: per target, its IP, final
service port and banner; the distractor hosts and their IPs. The completion report
can then say "deployed and verified", staff see the facts, and anchors whose answer
depends on the deployment (e.g. the service port) read it from there. This closes the
open item that `identified_service_port_2222.json` hard-codes its answer.

## Template contract (the hook for piece E and for automation)

For a template to be usable with transforms it must provide: `qemu-guest-agent`
installed (the option is set on the clone by the engine); **nftables installed**; the
service named by its profile's `service_type` **enabled and listening in the baseline**,
with a known adapter; a cloud-init drive (for IP configuration); and be a Proxmox
template (protected, linked-clone capable). A **template manifest** declaring this,
and which transforms it supports, is what lets a template be validated before use
and later be produced by a build recipe (infrastructure as code) instead of by hand.

## Build order within D

**D1 built 2026-11-24:** `app/services/transform_plan.py` (pure) plus template manifests in
`config/infra/templates/`. It collapses superseded transforms, orders phases, numbers
distractors, and checks every step against the template's manifest, reporting all problems at
once. Against today's real `ubuntu-ssh` manifest, levels 1-3 plan and levels 4-5 are refused
(no nftables, no curl): that is pinned by a test and goes away when the template is rebuilt.

D1 a pure planner: orders transforms into phases and checks each against the template's
declared capabilities (no I/O). D2 an agent executor over a fake client (tests first).
D3 the `ssh` adapter: port, banner text, firewall. D4 provisioner integration, session
events and deployed facts. D5 `add_hosts`. D6 `noise`.

**D2 built 2026-11-24:** `runtime/guest_agent.py` (`GuestExecutor`): the only code that talks to the
agent. **D3 built 2026-11-24:** `runtime/ssh_adapter.py`: `ensure_service` (unmask, keep socket
activation from overriding `Port`, a config named `00-` so its banner wins, `sshd -t` before restart,
then verify the effective config AND the listening sockets) and `apply_firewall` (its own nftables
table, never `flush ruleset`, checked with `nft -c` before loading, refuses rules that would block
the service port). Both are tested only against a fake executor.

**Third spike, 2026-11-24 (real executor + real adapter on a throwaway clone of `ubuntu-ssh`, destroyed after):**

- `wait_for_agent`: 133 s, the same as both earlier spikes, so that timing is reproducible.
- `wait_until_settled`: returned `error` after 18 s. Real `cloud-init status --wait` output is a row of
  progress dots followed by `status: error`; the parser handled it. The error recurs on the
  isolated, DHCP-less bridge; whether it is network-related is still unconfirmed.
- `ensure_service(2222, banner)`: sshd came up from the masked baseline; only sshd on 2222 (v4 and
  v6) plus the local resolver listened; `active` and `enabled`; a real ssh client saw the banner text.
- Idempotent: a re-run returned identical facts.
- Moving to 64322 with no banner: only 64322 listened (new pid), nothing on 22 or 2222; effective config
  `port 64322`, `banner none`.
- A deliberately bad drop-in was rejected by `sshd -t` and the adapter refused **before** restarting;
  sshd stayed up on 64322.
- `apply_firewall` refused with the real message "nftables is not installed in this template".

**Not yet exercised on a real guest:** the firewall itself (no nftables in the template), noise,
add_hosts, and boot on a real session bridge with a static cloud-init IP (so the settle behaviour
with a working network is unseen). A moved-away banner file stays on disk but is no longer referenced.

**D4 built 2026-11-24 (migration 014 unapplied):** `runtime/transform_engine.py` and its wiring.

- `SessionProvisioner(transform_engine=...)`: `prepare()` runs **before any VM is cloned** (an impossible
  level costs nothing); `apply()` runs after the VMs start and before the sensor. The default worker
  provisioner is wired with the engine; a session with no recorded framing is provisioned as before.
- Driven by the session's **recorded** framing snapshot (immutable), not the profile files.
- The agent and boot are gated per guest (`guest_ready` records the cloud-init state); each step records
  an event; a final `framing_applied` event carries the **deployed facts** (per target: VM, IP, port,
  banner, listening sockets). Every event is **committed as written**: the provisioner's failure path
  rolls back, which would erase the evidence of why a build failed. Failures use the existing `error`
  event type.
- **Levels buildable today: 1 and 2 only.** 3 needs distractor hosts (D5); 4 also needs nftables in the
  template; 5 also needs `noise` (D6) and curl. `POST /api/sessions/` and the instructor assignment
  refuse a level the infrastructure cannot build yet, with the reasons, before anything is queued.
- `ConfigLoader` takes an experience's infrastructure from its profile's `base` block (one source of
  truth); base target ids must be `target-01..` in order, and a profile's `experience_key` must match
  its folder.
- **Spoiler rule:** engine events contain the answer (a moved port, a banner). The completion report
  hides them from students and blanks an `error` event's detail; staff see everything.
- **Found by a database-backed test, invisible to every fake-backed one:** `session_events.event_type`
  is a closed CHECK set, so the engine's event types would all have been rejected in production.
  Migration 014 widens it; the test fakes now enforce the same set, and a live-constraint test keeps
  them in step.
- Cost: provisioning now waits for the agent and boot (about 2-3 minutes measured, up to 8 in the worst
  case) per target.
- Not yet run end to end: the worker is not enabled, and a full session (sensor, mirrors, three VMs)
  has not been provisioned with the engine in the loop.

## Decisions (2026-11-24)

1. **CONFIRMED** agent-based engine over cloud-init snippets.
2. **CONFIRMED** distractors are full VM clones for v1; optimise later.
3. **CONFIRMED** `firewall` is in-guest (nftables on the target) for v1. **Planned upgrade:**
   a dedicated layer-3 device (pfSense or another open-source router/firewall) between
   the participant and the targets, giving real segmentation. The `firewall` transform
   is the stable contract; only its implementation changes, so descriptors do not.
4. **CONFIRMED** the ssh `service_banner` is pre-auth banner text. The version-string request
   is dropped from the expert level (profile now `2026-11-24.3`). Faking a version string
   remains a hand-built-image concern.
5. **APPROVED** the agent spike (see below).

## Spike result (2026-11-24, run on pve18, VM destroyed afterwards)

A linked clone of `ubuntu-ssh`, `agent=enabled=1` set on the clone, NIC on the isolated
bridge `vmbr1_p05`, started, probed read-only, destroyed. Template 107 untouched.

- **The agent works.** `qemu-guest-agent` is installed in `ubuntu-ssh` (Ubuntu 22.04.5,
  package `1:6.2+dfsg-2ubuntu6.27`); setting `agent=enabled=1` on the clone is enough. It answered
  **133 s** after start. That is slow because the bridge had no DHCP and cloud-init waited on the
  network; on a real session bridge with a static cloud-init IP it should be faster, but the
  engine must use a generous agent wait (>= 180 s) and **measure** it, not assume.
- **The agent runs as root** and can `exec` and **`file-write` then `file-read`** (round trip
  verified). The client has `file-read` but **no `file-write` method yet**; D2 adds one.
- **sshd is deliberately off in the baseline** (second spike). `ssh.service` is **masked** and
  `ssh.socket` disabled; host keys exist (regenerated at first boot); `sshd -t` only complains
  about the missing `/run/sshd`, which is normal for a never-started service. No `Port` is
  configured and nothing in the template mentions 2222. So the baseline ships its service
  switched off, and **the engine's service step must unmask, configure and start it**, never
  assume it is running. (How the March run had ssh on 2222 is not explained by this
  template; it may have been rebuilt since. Ask the template's author.)
- **The agent answers before boot has finished.** It answered at ~128 s uptime while
  `cloud-init` was still `running`, and cloud-init later reported `error` (possibly just the
  isolated, DHCP-less bridge; unconfirmed). The engine needs a **readiness gate** after the
  agent answers (bounded wait for boot to settle), and must not treat a cloud-init `error` as
  fatal on its own: the per-transform postconditions are what decide.
- **Neither `nft` nor `iptables` is installed.** The in-guest `firewall` transform has nothing
  to drive. The template contract must require one (nftables), baked into the template, because
  installing it at deploy time would need internet access on an isolated segment.

