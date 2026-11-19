# Anchor play slice — plan and build record

Status: **BUILT on branch `play/anchor-slice`; migration 008 not yet applied live; not merged, not deployed.** Plan written and approved with changes 2026-11-19 (see "Approved changes" and "Build record" below; the sections after them are the original plan, edited for the token→flag rename). The design decisions below are
**provisional**; they will be revised after an end-to-end walkthrough of the
slice. Nothing here is built until approved.

## Approved changes (2026-11-19)

- **"Token" is reserved for the economy currency.** The per-session secret is
  a **flag** everywhere: `claim_type = 'flag'`, `session_anchor_flags`,
  routes, xAPI, docs.
- **One general flag submit** matches against all flags of the session; no
  anchor need be named. Finding a hidden anchor's flag reveals it.
  **Authoring rejects hidden + answer** (422, and a CHECK constraint).
- Contradictions: the student sees "This flag belongs to another session."
  with no identity; instructors see full detail.
- Flag delivery by the instructor endpoint is fine for the slice.
  **Main deferred item: plant flags in the VM at clone time.**
- Player UI: one page in the current frontend on comp-* primitives.
- Answer matching on **google-re2** (linear time), not `re`.

## As built (2026-11-19)

**Naming.** The per-session secret is a **flag**; "token" is reserved for the
economy currency. `claim_type` is `observed | flag | answer`; the table is
`session_anchor_flags`; the player's attempts are `anchor_claims`.

**Schema** (`db/migrations/008_anchor_play.sql`, additive): `anchors` gains
`prompt`, `visibility` (`listed | hidden_until_earned | hidden_until_debrief`),
`reveal_reason`, `claim_type`, `claim_spec`; new `session_anchor_flags`
(UNIQUE flag) and append-only `anchor_claims` (outcome `accepted | rejected |
already_awarded | contradiction | rate_limited`). No points column. CHECKs: a
hidden anchor needs a `reveal_reason`; hidden + answer is refused.

**Claims.** `POST /api/play/sessions/{id}/claims` takes `{value, anchor_id?,
proof?}`. A flag needs no anchor: it is matched against every flag of the
session. A flag issued to another session is a *contradiction*: no award,
recorded, shown to the student as "This flag belongs to another session."
with no identity, and to scoped staff in full. Proof annotates and never
gates. Every attempt is a row; 10 attempts per participant per anchor (flags:
per session) per 10 minutes, then 429, still recorded, not sent to the LRS.
Answers match on normalized strings or RE2 patterns (google-re2, so a
student's input cannot cause catastrophic backtracking).

**One path to an award.** A correct claim is an xAPI `claimed` statement sent
through the same ingest as every other evidence
(`app/services/evidence_ingest.py`); an incorrect one is `attempted` with
`result.success=false`. Authoring a flag or answer anchor creates its rule
(verb `claimed`, object `.../experiences/{exp}/anchors/{key}/`), and the
anchor-rule matcher is the only thing that awards. Answer keys and flag values
are never put in a statement.

**Awards.** Once per participant per lineage (`root_anchor_id`): a copy of an
anchor, or a later session, never awards twice. A later correct claim is
recorded as `already_awarded` ("accepted, already awarded"), appears in
history, goes to the LRS as `claimed`, and the anchor shows as
`previously_earned`. The automatic awarder runs the skill evaluator (0i) in a
savepoint.

**Rules.** An anchor with zero rules matches nothing. Moving an experience to
operational is refused with 422 `anchors_without_rules` while an enabled
anchor has none (retired versions are ignored).

**Who may do what.**
`POST /api/sessions/` resolves `play:*` from `experience.event_id` and, with no
event, falls back to the role's capability plus tenancy (`assert_can_play`):
org-owned experiences need the caller's own org; global experiences must be
operational; `super_admin` is unrestricted. Play routes and the completion view
require ownership of the session; staff are scoped by org (or by the
participant's org for global experiences). Flags are readable only by scoped
staff, never by the owner.

| route | who |
|---|---|
| `GET /api/play/sessions/{id}/anchors` | owning player |
| `POST /api/play/sessions/{id}/claims` | owning player |
| `GET /api/play/sessions/{id}/claims` | owning player (own history) |
| `GET /api/sessions/{id}/flags` | scoped staff |
| `GET /api/anchors/experiences/{id}/contradictions` | scoped staff |
| `GET /api/read/sessions/{id}/completion` | owner or scoped staff; adds `claims`, `contradictions`, `previously_earned` |

The contradictions list is under `/api/anchors/...` because
`assert_step12_read.py` pins the exact set of read routes under
`/api/read/experiences/...`.

**Frontend.** One page, `/sessions/[sessionId]/anchors`, on comp-* primitives
(no green, no hex); `ClaimsSection` in the completion view; the new fields on
the anchor authoring form. Disposable: R3 (Labs) re-renders the same API.

**Deferred.** Planting flags in the VM at clone time (until then staff read a
session's flags from the endpoint above). Instructor attestation, anchor
effects (story beat, economy tokens, territory), and a sweep that retries
claims whose LRS send failed (`anchor_claims.emit_error`).

**Known gaps.** `POST /api/sessions/{id}/complete` still calls
`assert_has_capability("play:submit", experience_id=...)` without an event, so
non-admin players are refused there, and it has no ownership check. Same cause
as the start-route bug fixed here; not changed in this slice.

**Commits** (branch `play/anchor-slice`, which contains
`phase0/0i-evaluator-rules`): `af796d9` 0i (the awarder also wrote fields the
proposals table does not have, so no automatic award had ever worked);
`80b0fdb` backend; `96ad9ef` frontend; `a94db3f` start-session authz, zero
rules, repeat play.

**Verification.** 224 tests pass on a scratch database built from
`db/schema.sql` + 008 (1 live-LRS smoke skipped). `assert_backend.py` and
`assert_step12_read.py` pass. `tsc` is clean and `eslint` has 0 errors.
`scripts/deploy_0c.sh --check` passes on the branch (trial build lists the new
route). Not run: the walkthrough on the live stack; the live-LRS smoke
(`FORGERANGE_LRS_SMOKE=1 pytest app/tests/anchors/test_play_lrs_smoke.py`
writes one statement to the Analytics node).

## Handover

State checked 2026-11-19 against the live DB: **008 is not applied**
(`schema_migrations` ends at 006; `anchors.prompt` does not exist), and a fresh
`pg_dump` of the live DB is identical to the committed `db/schema.sql`.

In order, on the Range Manager host, from `/opt/forgerange`:

1. Apply 008, then confirm: `set -a; . ./.env; set +a; ./db/apply.sh`
2. Re-dump the schema: `pg_dump --schema-only --no-owner --no-privileges -n forgerange -n public -n purser "$POSTGRES_URL" > db/schema.sql`
   (this reproduces the committed file exactly apart from the pg_dump version
   line), check `git diff db/schema.sql` shows only 008, commit.
3. Merge to `main`, push, then `sudo systemctl restart forgerange`.
4. Frontend: `scripts/deploy_0c.sh --check`, then `sudo scripts/deploy_0c.sh`
   (it deploys committed HEAD of this checkout, so be on `main`; it keeps the
   old build in `.frontend-pre0c/`, delete it when satisfied).
5. Session worker, by hand, for the walkthrough:
   `sudo -u forgerange -H bash -c 'cd /opt/forgerange && exec venv/bin/python -m runtime.session_worker'`
   It needs no env passed in: `app/config.py` calls `load_dotenv()`, which finds
   `/opt/forgerange/.env` (group-readable by `forgerange`). Stop it with Ctrl-C.
   Nothing else processes queued sessions.

## 0. Starting state (verified 2026-11-19)

- 0c (Next 16.4.6) is live: `frontend/.next/BUILD_ID` written 2026-11-16 19:30
  UTC, both units active.
- Migration 006 is applied to the live DB (`anchors.version`, `root_anchor_id`,
  `source_anchor_id` and both triggers exist). `phase0/anchor-versioning` is
  merged into `main`.
- Migration 007 (`global-exp/007-schema`) is **not** merged and **not**
  applied. It is still awaiting review.
- 0i is committed on branch `phase0/0i-evaluator-rules` (not merged):
  `5a3bb71` evaluator handles both/neither rule types plus the
  context-requirement 422/404 check; `bf063c2` parks
  `test_skill_evaluator_wiring.py`, whose three tests are red:
  `test_automatic_award_asserts_the_skill`,
  `test_automatic_award_without_a_met_rule_asserts_nothing`,
  `test_an_evaluator_fault_does_not_lose_the_award`. They fail because
  `award_anchors_for_evidence` still never calls the evaluator. `main` is
  clean at `d93d243`; the other 58 anchor tests pass.

## 1. Provisional design decisions

Shape: **Prompt / Claim / Proof**. A claim becomes an xAPI statement; the
anchor-rule matcher (`anchor_awarder._rules_match`) stays the only path to an
award.

1. **Visibility**: `listed` (default), `hidden_until_earned`,
   `hidden_until_debrief`. A hidden anchor is always revealed eventually, with
   the author's reason (no black boxes).
2. **Claim types v1**: `flag` (per-session), `observed` (no player input;
   sensor evidence only), `answer` (normalized string or regex). Instructor
   attestation later.
3. **Proof annotates, never gates.** One exception: a flag issued to a
   *different* participant's session never awards; it is recorded as a
   *contradiction* and surfaced to the instructor.
4. **No points on anchors; no points column.** Effects (story beat, economy
   tokens, territory) are a future additive table keyed on `anchor_awards.id`
   or `anchors.root_anchor_id`; nothing in this slice blocks it, and nothing
   for it is built.
5. **Every attempt is evidence, not a penalty.** Rate limit per participant per
   anchor. Students see their own attempt history.
6. **Events**: the individual claims and is awarded (skills follow the person).
   Claims carry `session_id`, and a session reaches its event through the
   experience, so a later team effect can join to the team without a schema
   change now.

## 2. Schema — migration `008_anchor_play.sql`

007 is unreviewed and unmerged, so this is **008**. It touches only `anchors`
and new tables, so it is independent of 007 and the two can be applied in
either order. Applied by Tim with `db/apply.sh`; kept on its own branch until
reviewed; `db/schema.sql` re-dumped afterwards.

**`anchors` — new columns** (all additive, with defaults, so existing rows and
rules are untouched):

| column | type | notes |
|---|---|---|
| `prompt` | text null | player-facing text. `description` stays author-facing. |
| `visibility` | text not null default `'listed'` | CHECK in the three values |
| `reveal_reason` | text null | shown when a hidden anchor is revealed. Required (422) when `visibility <> 'listed'`. |
| `claim_type` | text not null default `'observed'` | CHECK in `observed/flag/answer` |
| `claim_spec` | jsonb not null default `'{}'` | answer: `{"mode":"exact"\|"regex","accepted":[...],"normalize":["trim","casefold","collapse_ws"]}`. **Never returned by any player-facing endpoint.** |

Existing anchors get `observed`, which is what they effectively are today. The
006 freeze trigger compares `to_jsonb(NEW) - 'enabled'`, so the new columns are
frozen once an anchor has awards with no trigger change. The copy-on-edit path
(`anchors` version copy in the routes) must copy the new columns; a test pins
that.

**`session_anchor_flags`** (flag issued per session per flag anchor):
`id, session_id FK, anchor_id FK (RESTRICT), flag text, issued_at`;
`UNIQUE(flag)`, `UNIQUE(session_id, anchor_id)`. Flag is 128-bit
`secrets.token_urlsafe(16)` (formatted `FR{…}`), so a guess or collision is not a real risk and the
global UNIQUE is what makes "whose flag is this?" a single lookup.

**`anchor_claims`** (append-only attempt log, one row per attempt):
`id, session_id FK, participant_id FK, anchor_id FK null (RESTRICT),
claim_type, value_hash text` (sha256 of the submitted value),
`value_text text` (the submission, capped at 500 chars; for flags, stored),
`proof_text text null` (capped at 2000), `outcome text` CHECK in
`accepted / rejected / already_awarded / contradiction / rate_limited`,
`reason text null, contradiction_session_id uuid null,
evidence_record_id uuid null, emit_error text null, created_at`.
`anchor_id` is nullable because a flag submitted without an anchor can fail to
resolve to any anchor. A trigger rejects UPDATE of everything except
`evidence_record_id` and `emit_error` (set once, after the statement is sent),
and rejects DELETE. Index on `(participant_id, anchor_id, created_at)` serves
the rate-limit count; index on `(session_id)` serves the completion view.

No `points` column anywhere. No team columns.

## 3. xAPI shape and award path

- Verbs (new IRIs, `https://forgerange.local/verbs/`): `claimed` for an
  accepted claim, `attempted` for everything else (with `result.success=false`
  and a `reason` extension). Only `claimed` is matched by anchor rules.
- Object IRI: `https://forgerange.local/experiences/{experience_id}/anchors/{key}`.
  It is keyed on `key`, not anchor id, so a rule copied to a new anchor version
  keeps matching.
- Authoring a `flag` or `answer` anchor auto-creates its `anchor_rule`
  (`match_verb_iri=claimed`, `match_object_iri_prefix` = the object IRI), so
  the matcher stays the single path and nothing is special-cased in the
  awarder. `observed` anchors keep author-written rules on sensor verbs, as
  now.
- Context extensions on every statement: `experience_id`, `session_id`
  (`EXT_SESSION`, already how the completion view scopes evidence),
  `anchor_id`, `source=player_claim`, plus `claim_type`, `proof_text`,
  `contradiction` where relevant. The accepted answer is never put in a
  statement.
- The ingest body of `POST /api/evidence/xapi` moves into one service function
  (`app/services/evidence_ingest.py`) used by that route (behaviour unchanged,
  covered by its existing tests) and by the claim endpoint. The claim route
  writes the `anchor_claims` row first and commits, then sends the statement.
  If the LRS is down the claim row stays with `emit_error` set and the route
  returns 502, so the attempt is never lost. A retry sweep is out of scope for
  the slice (listed in section 9).
- **0i finish (part of this slice):** `award_anchors_for_evidence` calls
  `skill_evaluator` after a new award is created, inside a savepoint so an
  evaluator fault cannot lose the award. This turns the three parked tests
  green, and the branch merges ahead of the slice.

## 4. Routes

Player side, `app/routes/play_anchors.py`, capability `play:access` /
`play:submit`, and the caller must own the session (reusing the existing
session-ownership helper):

| route | purpose |
|---|---|
| `GET /api/play/sessions/{id}/anchors` | visible anchors: prompt, claim type, status (`open/awarded`), attempts used, attempts remaining, revealed reason for revealed hidden ones. Applies the visibility rules. Never returns `claim_spec`, rules, flags or other participants' data. |
| `POST /api/play/sessions/{id}/claims` | body `{anchor_id?, value, proof?}`. `anchor_id` is optional for flags; the flag resolves it. Session must be `running`. Returns the outcome and reason. |
| `GET /api/play/sessions/{id}/claims` | the caller's own attempt history |

Claim outcomes: flag found in this session → `accepted`; flag belongs to
another session → `contradiction`, no award, `contradiction_session_id`
recorded; unknown flag → `rejected`; answer matches after normalization →
`accepted`; otherwise `rejected`; already awarded → `already_awarded`
(idempotent, no second award); over limit → `rate_limited` (HTTP 429, still
recorded, not sent to the LRS). Rate limit: 10 attempts per participant per
anchor per 10 minutes, constants in one place; unresolved flags count against
a per-participant per-session bucket.

Read side:
- `session_completion` gains `claims` (own attempt history), the anchor version
  already shown, and a `contradictions` list. The student sees "a flag from
  another session was submitted at HH:MM" with no identity. Instructors and
  admins also get the other session and participant on
  `GET /api/read/experiences/{id}/contradictions` (`content:read` plus the
  existing org scoping).
- `GET /api/sessions/{id}/flags` (instructor/admin, `event:manage`-style
  capability, exact one decided at build) returns the issued flags. This is
  the stand-in for "the learner finds the flag in the VM". See section 9.

Authoring: `AnchorCreate/Update/Out` gain the five fields. `claim_spec` is
returned only to `content:write` holders. Validation at authoring time, as
422s in the anchor routes (not in `validation/engine.py`, which would need the
golden-test-first change; flagged below): `answer` needs a non-empty
`accepted`; a regex must compile, be at most 200 chars, and is run against
input capped at 500 chars; `flag` takes no spec; non-listed visibility needs
`reveal_reason`.

Flags are issued in the same transaction as the `queued` session insert
(`POST /api/sessions/`), not by the worker, so no worker change is needed
(the worker has no systemd unit).

## 5. Where the player UI lives

Options: the old frontend, wait for R0–R3, or a throwaway page.

**Recommendation: one minimal page in the current Next app, built on the
existing competition components, treated as disposable.**

- Waiting for R3 (Labs) delays the walkthrough behind R0–R2, which are M-sized
  and not started.
- The page is `frontend/app/(authed)/sessions/[sessionId]/anchors/page.tsx`
  with a small typed wrapper `frontend/lib/api/play.ts`. It reuses `Panel`,
  `StatusPill` and `SectionHead` only, adds no new flags or components, and
  uses no neon/`fr-*` styles, hex shapes or green (green means territory; an
  award uses the signal colour, not green).
- The API is what survives. R3 re-renders the same three endpoints with
  TanStack Query and generated types, so nothing built here is thrown away
  except one page file.
- The authoring side needs the five new fields on the existing anchor form;
  that is a small edit to a form R5 will rewrite anyway.
- **Deploy consequence:** this needs a frontend build, i.e. a deploy
  (`scripts/deploy_0c.sh`-style, run by Tim). The slice's backend can be
  walked via the pytest and curl before any frontend deploy; the page is the
  last step, and I will test the build in an isolated copy, not in place.

## 6. Test that walks the slice

`app/tests/anchors/test_play_slice.py`, one function plus helpers, in the
rolled-back-transaction style of the existing suites (live DB read path
untouched); the LRS is replaced by a recording fake injected at the ingest
service boundary, and the final LRS assertion is a separate, opt-in smoke
(section 8).

1. Author: experience with a flag anchor (listed), an answer anchor
   (listed) and an observed anchor, each with a skill context requirement, via
   the real routes (auth as an instructor).
2. Two participants each start a session (`running` set directly; no Proxmox).
   Flags exist for both sessions and differ.
3. Player GET shows three prompts, no `claim_spec`, no flags.
4. Wrong answer → `rejected`, recorded, no award. Right answer → `accepted`,
   award exists, `claimed` statement captured by the fake LRS.
5. Own flag → award. Participant B submits A's flag → `contradiction`, no
   award for B, `contradiction_session_id` = A's session, statement sent.
6. Observed anchor: sensor-style statement through the evidence ingest → award.
7. Skill assertion exists for the participant via the automatic awarder
   (the 0i path), asserted once per `root_anchor_id`.
8. Rate limit: the 11th attempt returns 429, is recorded, sends no statement.
9. Completion view: own attempts, awards with anchor version, and the
   contradiction (no identity for the student, identity for the instructor
   endpoint); another participant's attempts never appear.
10. Edit an awarded anchor → 409 plus copy-to-version carries the new columns.
11. `anchor_claims` UPDATE/DELETE blocked by the trigger.

Plus the existing three parked tests, which go green with the 0i finish, and
a small unit file for answer normalization and regex limits. `scripts/check_all.sh`
is extended with the new route presence in `assert_backend.py` and the
endpoint snapshot, so the API-freeze assert passes deliberately, not by
accident.

## 7. Build order

1. Merge `phase0/0i-evaluator-rules` after finishing the awarder wiring (turns
   three red tests green).
2. Branch `play/anchor-slice` from main: migration 008 + models + schemas.
3. Ingest service extraction, then claims/routes/authoring validation.
4. Completion-view additions.
5. The walk test, `check_all.sh`.
6. Frontend page and authoring fields, built and checked in an isolated copy.

Steps 1–5 need no deploy. Tim applies 008 and restarts the backend; I give the
exact commands and leave the migration on the branch until reviewed.

## 8. Slice walkthrough against the real stack

1. Tim applies 008 and restarts `forgerange.service`.
2. Author the experience (UI or curl), start a session as a participant.
3. A session must reach `running` for claims to work. That requires the
   session worker started by hand and a free Proxmox slot. If a real VM is not
   wanted for the walkthrough, a session row can be moved to `running` by
   hand as an operator step, which I will not do against the live DB without
   being asked.
4. Statements sent to the LRS are verified by querying the Analytics LRS by
   `session_id` extension; the recorded `lrs_statement_id` on each
   `evidence_records` row ties them together.

## 9. Open questions and known gaps

- **Flag delivery.** The slice does not put the flag into the VM. The
  instructor flags endpoint stands in for "the learner finds it". Real
  delivery (guest agent / cloud-init / provisioner file drop) belongs to the
  runtime stack and is a separate piece of work. Is the stand-in enough for the
  walkthrough?
- **Hidden anchors and claims.** A player cannot submit an `answer` claim to an
  anchor they cannot see, so in v1 hidden anchors are effectively `observed`
  or `flag`. Flag claims work without `anchor_id`, which makes
  hidden flags a natural "discover and enter" mechanic. Is that the intent?
- **Contradiction wording to students.** Plan shows "a flag from another
  session was submitted" and no identity. Confirm that is acceptable, or
  whether they should see nothing and leave it to the instructor.
- **Validation engine.** Claim-type checks live in the anchor routes. Making
  "a flag anchor needs a rule" a measurability blocker means a golden-case
  change in `validation/engine.py` and the authoring contract first. Not in
  the slice unless wanted.
- **Regex safety.** Pattern is instructor-authored; input is student-supplied.
  Caps limit the risk but Python's `re` has no timeout. Option: the `regex`
  package with `timeout=` (new dependency). Plan uses caps only.
- **Retry of failed LRS emission.** An accepted claim whose statement could
  not be sent keeps `emit_error` and no award until retried. A sweep is out of
  scope; the 502 tells the player to retry the claim, which is idempotent.
- **Rate-limit rows.** Recording every `rate_limited` attempt means an abusive
  client can grow `anchor_claims`. Acceptable for the slice; a coalescing rule
  can follow.
- **Instructor attestation, effects, team awards**: not built, not blocked.
- Migration 007 remains unreviewed and is not a dependency of this plan.
