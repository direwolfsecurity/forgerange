# Difficulty, Dreyfus level and perspective

For Practice labs, levels are three (1, 3, 5) and defined in `practice_environment.md` (2026-12-24).

Status: **design, 2026-11-24. Nothing here is built.** Decided items are marked
DECIDED (the user's words, 2026-11-24). Everything marked PROPOSED needs a yes
before it is built. Extends `play_and_evidence.md` §3 (difficulty is transforms,
not artifacts) and `evidence_model.md` (the two Dreyfus context axes).

## The problem this solves

Online labs carry a creator rating (easy / medium / hard / insane) and a community
rating. The two rarely agree, and neither says what the words mean. ForgeRange does
not rate difficulty. It **records what was deployed** and reports it.

## DECIDED

1. **A Dreyfus level is a published definition, not an opinion.** Every level
   resolves to two concrete, deployed values: an *instruction level* and an
   *environment complexity*. There is no creator rating and no community rating.
2. **The report states what was played.** "This learner played *<ATT&CK step>*
   from *<perspective>* at *<Dreyfus level>*", and the level links to the actual
   deployed instruction level and environment complexity, next to the sensor data
   and the learner's anchor guesses and responses. An instructor or the learner can
   see exactly what "novice" meant for that run.
3. **Perspective is a field of the experience**, not a separate class catalogue.
   One experience can be played from different perspectives: offensive, defensive,
   investigative (not red / blue). Red will later be automated by another part of
   the platform, which is what makes one experience playable from every side.
4. **What a player picks:** the ATT&CK step, the perspective, the Dreyfus level.
   Everything else is generated. **Perspective is either chosen by the player or
   assigned by their instructor when they are in a class**; the session records
   which (`chosen` / `assigned`) and by whom, so a report can say it was assigned.
5. **Two axes, generators not artifacts** (already in `play_and_evidence.md` §3):
   an environment transform set applied to a base target, and an instruction set.
   One base target plus one descriptor covers every level, so the old
   5 levels x 3 sides = 15 labs collapses into one experience.

## CONFIRMED 2026-11-24 (were proposals)

- v1 has the five preset levels only.
- Anchors reference the level; the two free-text `min_*` columns go (golden test first).
- Perspective: see item 4 above.

## PROPOSED

### Axes are ordered scales with written definitions

Each axis is an ordinal, five steps, stored as a rank (never compared as text).
Each step has a published definition naming the concrete thing deployed. Strawman
for *network service identification* (to be refined by the author, not invented per lab):

| Step | Instruction level | Environment complexity |
|---|---|---|
| 1 | exact command given (`nmap -sT 192.168.10.1`) | one target, default service settings |
| 2 | tool and goal named | service on a non-default port |
| 3 | goal, hints available on request | + distractor hosts |
| 4 | goal only ("find the web server") | + firewall / segmentation |
| 5 | outcome only ("find the vulnerable server") | + decoys, non-standard banners, noise |

### A level is a defined point on the two scales

Novice = (1, 1) … expert = (5, 5), so a level and its deployed axes are 1:1 and the
report can show both. v1 offers the five preset levels only (confirmed 2026-11-24). Free-form combinations
(explicit instructions in a complex environment) come later and are reported as
"custom" with their two numbers, never given a level name.

### The session records the framing it actually ran

At play start, a resolver composes `(experience, perspective, level)` into a
deployment profile (instruction set + transform set + perspective driver),
provisions it, and **stores a snapshot on the session**: level, instruction level,
environment complexity, perspective, the transforms applied, and the versions of
the definitions used. A later edit to a definition never rewrites a past report.
The same values are emitted as xAPI context (`dreyfus_instruction`,
`dreyfus_environment`, plus level and perspective).

### Anchors reference the level, not two free-text columns

Today `anchor_context_requirements` carries `dreyfus_level` plus two free-text
columns, `min_instruction_scaffolding` and `min_environment_ambiguity`, compared as
strings. Their direction is ambiguous and nothing supplies the context at play
(the evaluator is always called with `context={}`, so awards collapse to novice).
Proposed: keep `dreyfus_level`, derive the axes from the level definition, drop the
two columns, and have the evaluator read the **session's recorded framing**. This
changes lifecycle/evaluator semantics, so a golden pytest case is written and seen
failing first (see `forge_range_authoring_contract.md`).

### Perspective

An experience declares the perspectives it supports. The player chooses one at
start; it is stored on the session. v1 supports **offensive** only: the learner is
the actor and the target is passive, which is what the runtime does today.
**Defensive and investigative need something to happen**: scripted adversary
traffic to detect, or logs and captures to analyse. That is an *adversary driver*,
a separate component to design later, and it is the piece that will also automate
red. Until it exists an experience simply does not list those perspectives.

## Descriptor files (piece B, built 2026-11-24)

- `config/difficulty/scales.json`: the two axes, five written steps each, and the
  five levels as points on them (global, versioned).
- `config/experiences/<key>/profile.json`: per experience: base target(s), the
  levels offered, perspectives offered, `environment_steps` (cumulative transform
  lists) and `instructions` (one text per perspective per step, not cumulative).
- `app/services/experience_profile.py`: `validate_scales`, `validate_profile`,
  `resolve(profile, scales, perspective, level)` -> a JSON snapshot with
  `descriptor_hash`, and `render_instruction`. Pure; tested in
  `app/tests/difficulty/`.
- Transform vocabulary (the contract the engine will implement): `service_port`,
  `service_banner`, `add_hosts`, `firewall`, `noise`. Later ops on the same target
  override earlier ones, and a later `firewall` replaces any earlier one. Resolving
  refuses a level whose final firewall would block its own target's service port.
- `runtime/config_loader.py` does **not** read these yet and `experience.json` is
  unchanged: nothing here is deployed until the transform engine (piece D) exists.

## Piece C: session framing (built 2026-11-24, unapplied)

Migration `013_session_framing.sql` and the code that uses it:

- `experience_sessions` records `dreyfus_level`, `instruction_level`, `environment_level`,
  `perspective`, `framing_source` (`chosen` | `assigned`), `framing_assigned_by`, the full
  resolved `framing` snapshot and its `framing_hash`. A trigger makes them immutable.
- `experience_participants` gains `assigned_perspective` / `assigned_level` (+ who, when).
  An instructor sets them via `PUT /api/experience-participants/{id}`; a player's request
  that disagrees gets 409.
- An experience opts in with `metadata_json.profile = "<folder under config/experiences/>"`.
  Without it a session records no framing and behaves as before (novice).
- `POST /api/sessions/` accepts optional `perspective` and `level` (defaults offensive, novice).
- Each award freezes its session's framing into `anchor_awards.context_json`, taken from the
  session the evidence names (xAPI context extension), else the session covering the evidence
  time. The manual award route ignores any framing the caller sends.
- The evaluator earns the levels an anchor declares that are at or below the level played
  (by rank). No recorded framing: novice only, as before.
- `GET /api/read/sessions/{id}/completion` returns `framing`; staff additionally get the
  deployed transforms and who assigned it (a student would otherwise see the answer).
- `anchor_context_requirements.min_*` are no longer used or mapped. Migration 013 only relaxes
  NOT NULL; **a later migration drops them** once this code is deployed.

## Consequences

- The report answers "what did novice mean here?" from recorded facts.
- Because deployed parameters are recorded, ForgeRange can later compare *measured*
  outcomes (solve rate, time, hints, noise) against the stated level. That is the
  "does noise drop as environments open up" question in `evidence_model.md`, and it
  replaces the creator-versus-community rating gap with data.

## Open

- **Anchors that name a port.** `config/anchors/identified_service_port_2222.json`
  hard-codes the answer. When the port is a transform (22 .. 64322) the anchor's
  expected answer must come from the resolved profile for that session.

- The written definition of each step, per skill (authored; the table above is a strawman).
- Whether definitions are versioned in the DB or in `config/` JSON (the generator
  JSON is the descriptor, so probably `config/` with a version recorded on the session).
- The adversary driver's design.
- Exact encoding of the descriptor keys (`evidence_model.md` lists this as open).

## Build order

A. This document (decisions).  B. One experience-profile descriptor (skill,
perspective, level -> transform set + instruction set).  C. Record framing on the
session; fix the evaluator comparison (golden test first).  D. Transform engine:
apply transforms after clone. Target-build automation plugs in here.  E. Base
templates and hand-built CVE images.
