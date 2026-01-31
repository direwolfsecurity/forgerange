# FORGERANGE_MVP_DEMO_EXPERIENCE.md

## Purpose
This document defines the **single demonstrable ForgeRange MVP experience**.  
It constrains all V2 Phase 1 work and prevents scope drift.

This is **not** a feature list.  
This is the *minimum proof of value*.

---

## 1. Learner Profile

- **Role:** Student learner  
- **Skill model:** Dreyfus (level may be selected or defaulted)  
- **Initial assumption:** Dreyfus = *Novice* (unless overridden)  
- **Framework context:** MITRE ATT&CK (task-specific proficiency unknown)

ForgeRange does not assume mastery. It records *how* learners approach an unfamiliar task.

---

## 2. Scenario Prompt (Start State)

The learner is presented with:
- A short scenario: *“You are investigating an unfamiliar networked environment.”*
- A clear objective: **“Find the web server.”**
- Instructions that vary by Dreyfus level:
  - **Novice (default):** explicit, step-by-step guidance (e.g., exact `nmap` command)
  - **Higher levels (future):** progressively implicit instructions
- Environment complexity matched to the Dreyfus level

The learner understands the task in under 60 seconds.

---

## 3. Learner Decisions (Observable Agency)

The learner makes **2–3 meaningful decisions**, including:
- Which tool to use (e.g., `nmap`)
- Which options / switches to apply
- Whether to follow explicit instructions or explore

Decisions are observable via:
- Network traffic
- Host-based agent signals (Kali box)

Wrong paths are allowed.

---

## 4. Learner Action (Concrete Output)

The learner submits:
- IP address of the identified web server
- TCP port number
- *(Optional)* detected service (Apache / Nginx / IIS) and version

No external tools required beyond the provided environment.

---

## 5. Completion Condition

The experience completes when any of the following occur:
- Learner submits their answer
- Learner requests feedback / hint
- Time limit expires (if enforced)

Completion ≠ correctness.  
Completion = **evidence exists**.

---

## 6. Evidence Captured (Minimum Viable Telemetry)

ForgeRange records:
- Start time
- End time (time on task)
- Submitted answer(s)
- Network activity headers / traffic indicators
- Tool usage signals (implicit via traffic or agent)

No scoring. No judgment. No automation.

---

## 7. Instructor View (Conceptual)

An instructor can see:
- Scenario context
- Selected or default Dreyfus level
- Learner’s submitted answers
- Ground truth (environment reality)
- Raw evidence (timestamps, traffic presence)

This provides explainability, not grades.

---

## 8. Explicit Exclusions (Non-Negotiable)

This MVP does **not** include:
- Points or scoring
- Automated assessment
- Judgments of correctness
- Difficulty labels (easy / medium / hard)
- Leaderboards
- Multiplayer or team mechanics
- Analytics dashboards
- Content marketplaces
- AI instructors or content generation
- Infrastructure orchestration

All excluded items are **V3+ only**.

---

## 9. MVP Claim

**With this demo, ForgeRange proves that hands-on, experiential learning can be made measurable, explainable, and repeatable—without reducing learning to points, badges, or black-box scoring.**
