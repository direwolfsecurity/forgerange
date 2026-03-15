# ForgeRange V3 — Non‑Goals

## Purpose

This document exists to **prevent scope creep**.

ForgeRange V3 introduces a powerful new capability—**real evidence ingestion**—and that power makes it especially vulnerable to accidental overreach. These non‑goals define what V3 deliberately refuses to become.

If a proposed feature conflicts with any item in this document, it is **out of scope for V3**, regardless of desirability.

---

## Absolute Non‑Goals

### 1. V3 Will Not Simulate Learning

ForgeRange V3 will not:
- fabricate activity
- simulate targets
- mock network traffic
- seed evidence to demonstrate flows

If a real system interaction does not occur, V3 remains silent.

---

### 2. V3 Will Not Accept Self‑Reported Outcomes

V3 will not accept:
- screenshots
- command history
- uploaded logs from participant systems
- written explanations as proof
- instructor checkboxes

Participant claims are **inputs**, not evidence.

---

### 3. V3 Will Not Teach Tools

ForgeRange V3:
- does not teach nmap
- does not teach metasploit
- does not teach kali
- does not validate tool correctness

Tool choice, correctness, and pedagogy live **outside** the evidence layer.

---

### 4. V3 Will Not Infer Intent or Skill

V3 does not:
- infer learning intent
- infer mastery
- infer proficiency
- assign skill levels

Evidence only answers:
> *Did something observable happen?*

Anything beyond that belongs to later layers.

---

### 5. V3 Will Not Replace Instructors

V3 is not:
- an automated grader
- a replacement for facilitation
- an adjudicator of effort

Instructors interpret outcomes; V3 provides **ground truth**.

---

### 6. V3 Will Not Optimize for UX

In V3:
- correctness beats convenience
- observability beats polish
- traceability beats speed

A confusing but truthful system is preferred over a smooth but misleading one.

---

### 7. V3 Will Not Support Bring‑Your‑Own Attacker Systems

V3 explicitly does **not** support:
- personal laptops
- home lab attacker machines
- uncontrolled VPN ingress

All participant activity must occur from **ForgeRange‑provisioned systems**.

---

### 8. V3 Will Not Store Interpretation as Fact

V3 will not persist:
- anchor awards as immutable truth
- framework conclusions as evidence
- skill achievements as facts

Only **raw evidence** is durable.

---

### 9. V3 Will Not Be a SIEM

ForgeRange V3 is not:
- a SOC platform
- a log aggregation service
- a real‑time alerting engine

It consumes observations **only as required to support learning evidence**.

---

### 10. V3 Will Not Chase Completeness

V3 does not aim to:
- cover all cyber domains
- support all protocols
- satisfy all curricula

V3 aims to be **correct, minimal, and extensible**.

---

## Summary Rule

If a feature:
- makes demos easier but truth weaker
- improves polish but reduces traceability
- adds interpretation before evidence

…it is out of scope for V3.

---

## Closing Statement

ForgeRange V3 is intentionally narrow.

Its job is not to be impressive.
Its job is to be **honest**.

Everything else can wait.

