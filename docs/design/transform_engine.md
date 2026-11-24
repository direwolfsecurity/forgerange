# Transform engine (piece D)

Status: **design, 2026-11-24. Nothing here is built.** Follows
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
installed and enabled; the service named by its profile's `service_type`, with a
known adapter; a cloud-init drive (for IP configuration); and be a Proxmox
template (protected, linked-clone capable). A **template manifest** declaring this,
and which transforms it supports, is what lets a template be validated before use
and later be produced by a build recipe (infrastructure as code) instead of by hand.

## Build order within D

D1 a pure planner: orders transforms into phases and checks each against the template's
declared capabilities (no I/O). D2 an agent executor over a fake client (tests first).
D3 the `ssh` adapter: port, banner text, firewall. D4 provisioner integration, session
events and deployed facts. D5 `add_hosts`. D6 `noise`.

## Decisions needed

1. Agent-based engine (as already decided) over cloud-init snippets: confirm.
2. Distractors as full VM clones for v1, optimizing later: acceptable?
3. `firewall` in-guest for v1, not the Proxmox firewall: acceptable?
4. The ssh `service_banner` becomes pre-auth banner text; the version-string request in the
   expert profile is dropped or moved to a hand-built image: which?
5. `ubuntu-ssh` needs `qemu-guest-agent` verified (and installed if missing) before D4.
   One cheap spike: clone it, set `agent=1`, start, see whether the agent answers, destroy it.
