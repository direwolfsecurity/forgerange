# ForgeRange V3 — Target Model Constraints

## Purpose

This document defines what constitutes a **legitimate target** in ForgeRange V3.

Targets are a critical boundary in the evidence loop. If targets are allowed to become smart, authoritative, or pedagogical, the integrity of evidence collapses. These constraints ensure targets remain **real, observable, and subordinate** to the evidence system.

---

## Core Principle

> **Targets exist to be interacted with and observed — never to decide, judge, or report learning.**

A target’s only role is to respond to real actions in a way that can be independently observed by sensors.

---

## What a Target Is (V3 Definition)

In ForgeRange V3, a target is:
- a real system (virtual or physical)
- deployed on real infrastructure
- exposing real interfaces (network, protocol, I/O)
- capable of changing state in response to interaction

Targets are **not** abstractions, simulations, or instructional scaffolds.

---

## What a Target Is Not

Targets must **not**:
- award completion
- generate evidence
- self‑report success
- validate participant actions
- embed pedagogical logic
- communicate directly with anchors

If a target claims success, it is lying by definition.

---

## Target Hosting Constraints (Proxmox)

### Infrastructure Assumptions

ForgeRange V3 assumes **Proxmox** as the execution substrate for targets.

Proxmox is responsible for:
- hosting target virtual machines
- network segmentation and isolation
- lifecycle operations (start, stop, reset)

Proxmox is **not**:
- a source of evidence
- an evaluator of behavior
- a pedagogical component

---

### Target VM Requirements

Each target VM must:
- run a real operating system
- expose at least one real service or interface
- respond deterministically to interaction
- be resettable to a known baseline

Targets may be ephemeral, disposable, or templated.

---

## Network Reality Requirement

All target interactions must traverse a **real network path**.

This implies:
- no localhost shortcuts
- no shared process space with participants
- no in‑process mocking

If traffic does not cross a network interface, it is not valid evidence.

---

## Target Simplicity Rule

Targets should be:
- intentionally boring
- minimally configured
- behaviorally predictable

Complexity belongs in **participant reasoning**, not target design.

---

## Canonical V3 Target Type

### Network Service Target

The canonical V3 target is a **single exposed network service**.

Examples:
- SSH on a non‑standard port
- HTTP service with default banner
- MQTT broker
- Modbus TCP endpoint

The service does not need to be exploitable. Identification alone is sufficient.

---

## Target–Sensor Relationship

Targets do not know sensors exist.

Sensors:
- observe traffic to and from targets
- do not require cooperation from targets

Any design requiring a target to emit learning signals violates V3 constraints.

---

## Target Attribution Constraints

Targets must be attributable via:
- IP address
- port
- protocol
- interface

Targets must **not** embed participant identity.

Attribution is resolved externally by ForgeRange using sensor observations.

---

## Reset and Reuse

Targets:
- may be reused across experiences
- may participate in multiple frameworks
- may be reset between participants

Evidence remains valid even if the target is later destroyed.

---

## Anti‑Patterns (Explicitly Forbidden)

The following patterns are disallowed in V3 targets:

- “Success pages” or banners
- API callbacks to ForgeRange
- Embedded scoring logic
- Scripted confirmation messages
- LMS‑style completion endpoints

If a target explains what happened, it is doing too much.

---

## Summary Rule

> **Targets must remain dumb, observable, and replaceable.**

Any intelligence added to targets weakens the authority of evidence.

---

## Closing Statement

Targets are props in the learning environment — not narrators.

Their silence is a feature.

