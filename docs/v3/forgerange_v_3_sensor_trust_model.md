# ForgeRange V3 — Sensor Trust Model

## Purpose

This document defines the **trust boundary** at the heart of ForgeRange V3.

Sensors are the only entities authorized to assert that something happened in the real world. This makes them the most sensitive and security‑critical component of the V3 architecture. These constraints ensure sensors remain **authoritative observers**, not participants, judges, or narrators.

---

## Core Principle

> **If a sensor did not observe it, ForgeRange must assume it did not happen.**

Sensors are the sole source of truth for evidence. All higher‑level reasoning depends on this assumption.

---

## Sensor Authority Boundary

Sensors are granted a single, narrow authority:

> **To report raw observations of real system behavior.**

Sensors are explicitly *not* authorized to:
- award anchors
- infer success or failure
- interpret participant intent
- validate learning objectives
- communicate with participants

Any sensor that performs interpretation violates the V3 trust model.

---

## What a Sensor Is

In V3, a sensor is:
- a real process or service
- running on infrastructure controlled by ForgeRange
- positioned to observe real interactions
- external to participant and target control

Examples include:
- passive network observers
- protocol‑aware monitors
- hardware or I/O observers

---

## What a Sensor Is Not

Sensors are not:
- agents installed on participant systems
- plugins inside target services
- scripts invoked by participants
- UI‑driven reporters

Any observer the participant can tamper with is disqualified by default.

---

## Sensor Placement Requirements

Sensors must be placed such that:
- participants cannot bypass them
- targets cannot selectively suppress observations
- traffic must traverse the sensor’s observation point

Typical placements include:
- network bridges
- mirrored interfaces
- inline taps

---

## Sensor Independence Rule

Sensors must be **independent** of both:
- participant environments (e.g., Kali VMs)
- target environments (e.g., service VMs)

This separation ensures no single compromised system can fabricate evidence.

---

## Sensor Authentication & Identity

Sensors must possess:
- a stable identity
- a ForgeRange‑managed trust relationship

Participants must never:
- authenticate as sensors
- submit observations
- proxy evidence on behalf of sensors

Sensor identity is infrastructural, not user‑level.

---

## Sensor Failure Semantics

Sensor failure is treated conservatively.

If a sensor:
- is offline
- loses visibility
- produces malformed observations

Then:
- evidence generation halts
- anchors depending on that evidence become ineligible

Absence of evidence is **not** interpreted as failure by participants.

---

## Sensor Minimalism Rule

Sensors should collect:
- the smallest observation necessary
- in the most neutral form possible

Sensors must avoid:
- enrichment
- correlation
- inference

Those responsibilities belong to later layers.

---

## Multi‑Sensor Coexistence

V3 allows:
- multiple sensors observing the same target
- different sensor types producing distinct evidence

Evidence from multiple sensors may coexist without reconciliation at the sensor layer.

Interpretation is deferred.

---

## Sensor Evolution Constraint

New sensor types may be added in future versions, but:
- existing evidence semantics must remain valid
- prior evidence must not be reinterpreted retroactively

Sensors evolve; evidence remains immutable.

---

## Anti‑Patterns (Explicitly Forbidden)

The following patterns violate the sensor trust model:

- “Success detected” signals
- Target‑embedded reporting agents
- Participant‑submitted logs
- Instructor‑triggered observations
- Sensors that depend on UI state

If a sensor knows *why* something matters, it is doing too much.

---

## Summary Rule

> **Sensors observe reality; ForgeRange reasons about it.**

Blurring this line breaks the system.

---

## Closing Statement

Sensors are ForgeRange’s eyes, not its brain.

They must remain blind to meaning in order to preserve truth.

