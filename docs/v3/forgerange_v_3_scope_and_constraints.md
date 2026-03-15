# ForgeRange V3 — Scope & Constraint Document

## Purpose

ForgeRange V3 introduces **real, writable learning loops** grounded in **observable system behavior**, while preserving the architectural correctness established in V2.

V3 is not a feature expansion. It is a **shift in authority**:
- from declared learning
- to **evidence-derived learning**

This document defines what V3 *is*, *is not*, and the constraints all future design must obey.

---

## Relationship to V2 (Closed)

**V2 is complete and frozen.**

V2 successfully delivered:
- Organizational, team, and user foundations
- Canonical experience composition (frameworks, dimensions, constraints, targets)
- Read-only authoring views
- Deterministic validation logic
- A stable backend truth layer

**V3 MUST NOT:**
- Rework V2 data models
- Reinterpret V2 semantics
- Introduce writable authoring flows that bypass evidence

V2 defines *what an experience is*.  
V3 defines *how reality proves it happened*.

---

## Core V3 Principle (Hard Constraint)

> **No learning outcome may be awarded unless a participant causes a real, externally observable system interaction that is independently recorded by ForgeRange.**

Corollaries:
- If the system cannot observe it, it did not happen.
- If it did not happen, it cannot count.

This principle overrides:
- UI interactions
- Instructor judgment
- Participant claims
- Tool screenshots
- Self-reported results

---

## What V3 Is Responsible For

V3 introduces exactly one new responsibility:

> **Authoritative ingestion of real-world observations and their transformation into evidence.**

Everything else (frameworks, anchors, skills, pedagogy) remains an interpretive layer built atop that evidence.

---

## What V3 Explicitly Does NOT Do

V3 will **not**:
- Teach tools
- Judge intent
- Infer learning without evidence
- Replace instructors
- Simulate activity
- Accept manually entered outcomes
- Generate evidence without a corresponding real-world event

V3 is not a simulator.  
V3 is not a grading engine.  
V3 is an **evidence engine**.

---

## The Minimal Writable Loop (Authoritative)

All writable behavior in V3 must conform to the following loop:

```
Participant
  → Action
    → Target
      → Sensor
        → Evidence
          → Interpretation (Anchor / Framework)
```

### Non‑negotiable properties

- Participants never write evidence
- Targets never self‑report success
- Sensors observe; they do not decide
- Evidence is append‑only
- Interpretation is always derived, never stored as fact

---

## First‑Class Concepts Introduced in V3

### Sensors

Sensors are **trusted observers** of reality.

They:
- exist outside participant control
- observe real system behavior
- produce observations, not conclusions

Sensors are the *only* entities allowed to generate evidence.

---

### Evidence

Evidence represents:
- a specific observation
- at a specific time
- on a specific target
- attributed to a specific participant
- observed by a specific sensor

Evidence is:
- factual
- immutable
- interpretation‑free

Evidence is **not**:
- a success indicator
- a skill claim
- a grade

---

### Anchors (Reframed)

Anchors in V3:
- do not check student work
- do not inspect tools or commands
- do not infer intent

Anchors are **pure evaluators**:

> *Given this evidence, does the assertion hold?*

---

## V3 Scope Boundary

### In Scope
- Sensor registration and lifecycle
- Evidence ingestion and storage
- Attribution of evidence to participants and targets
- Deterministic evaluation eligibility

### Explicitly Out of Scope
- Exploit automation
- Red/blue orchestration
- Skill scoring
- Instructor overrides
- UI polish
- Analytics beyond raw evidence visibility

---

## Canonical V3 Use Case

V3 will be validated against a single canonical loop:

> **Network Service Identification**

Rationale:
- Real but low‑risk
- Tool‑agnostic
- Observable
- Binary
- Generalizable to cyber, ICS, and Cyber‑EM domains

If V3 cannot support this loop cleanly, it is not ready to expand.

---

## Target & Infrastructure Constraints (Proxmox)

V3 assumes **real infrastructure**, not simulated targets.

### Target Requirements
- Targets are deployed as real virtual machines
- Targets expose real network services
- Targets do not self‑report status or success
- Targets may be disposable and resettable

Targets exist solely to be interacted with and observed.

---

### Participant Environment (Kali)

For V3:
- Participants are provided a **real Kali Linux VM**
- Kali VMs are provisioned and controlled by ForgeRange infrastructure
- Bring‑Your‑Own attacker systems are explicitly **out of scope**

This ensures:
- attribution
- controlled networking
- consistent observability

---

### Proxmox Role

Proxmox is considered **execution substrate**, not pedagogy.

Responsibilities:
- Host Kali participant VMs
- Host target VMs
- Provide network segmentation
- Support traffic observation (mirroring / bridges)

Proxmox itself does **not** generate evidence.

---

## Architectural Laws Imposed by V3

1. **Reality First**  
   The system must observe the world before reasoning about it.

2. **No Phantom Learning**  
   Absence of evidence is non‑occurrence, not failure.

3. **Interpretation is Plural**  
   One evidence record may satisfy multiple frameworks or anchors.

4. **Evidence is Durable**  
   Evidence outlives experiences, frameworks, and UI versions.

5. **Systems Over UX**  
   Correctness beats convenience.

---

## V3 Success Criteria

V3 is successful when:
- A real participant interacts with a real target
- A real sensor observes the interaction
- ForgeRange records evidence without manual intervention
- An anchor evaluates using only that evidence
- No part of the loop can be faked via UI or database writes

If this happens once, V3 is viable.

---

## Closing Statement

ForgeRange V3 is where the project stops pretending.

From this point forward:
- learning must leave a trace
- traces must be observable
- observations must be authoritative

Everything else is optional.

