# Difficulty, Dreyfus level and perspective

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
   Everything else is generated.
5. **Two axes, generators not artifacts** (already in `play_and_evidence.md` §3):
   an environment transform set applied to a base target, and an instruction set.
   One base target plus one descriptor covers every level, so the old
   5 levels x 3 sides = 15 labs collapses into one experience.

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
report can show both. v1 offers the five preset levels only. Free-form combinations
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

## Consequences

- The report answers "what did novice mean here?" from recorded facts.
- Because deployed parameters are recorded, ForgeRange can later compare *measured*
  outcomes (solve rate, time, hints, noise) against the stated level. That is the
  "does noise drop as environments open up" question in `evidence_model.md`, and it
  replaces the creator-versus-community rating gap with data.

## Open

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
