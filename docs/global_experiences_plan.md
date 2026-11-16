# Global experiences — plan

Status: **draft for review, 2026-11-16. Nothing here is built.** Schema would
go in migration 007.

## What is being asked for

One experience that every organisation can run, authored and maintained once
by the platform. It follows the pattern targets already use: a row with
`org_id IS NULL` is global.

Four rules were given with the requirement:

1. A global experience is `experiences.org_id IS NULL`.
2. Only `super_admin` may write to it.
3. An org that wants to change one makes its own copy, which records where it
   came from.
4. Evidence stays org-scoped. Running a global experience never lets one org
   see another org's participants, sessions, awards or evidence.

## Facts that shape the plan

Checked against the live database and `main` on 2026-11-16.

| Fact | Consequence |
|---|---|
| 11 of 83 experiences already have `org_id NULL`. All 11 are `draft`, with no anchors, sessions or evidence. | They become global the moment the rule ships. They look like leftovers, not intended global content. Decide their fate before 007 (open decision 1). |
| `fk_experiences_org` is `ON DELETE SET NULL`. | Deleting an org would turn every experience it owns into a global one, visible to all orgs. Must change. |
| `require_same_org(exp.org_id, user)` guards 33 call sites in 13 route files. For a NULL `org_id` it returns 404 to everyone except `super_admin`. | Today a global experience is invisible to org users. Read access has to be opened deliberately, one kind of route at a time. |
| `app/routes/sessions.py` (`_can_view_session`) already treats a NULL `org_id` as "skip the org check": any instructor holding `content:read` in any org passes. | On a global experience this would let org A's instructor open org B's participant sessions. It breaks rule 4 and must be fixed in the same change that opens reads. |
| `experiences` already has `version` and `supersedes_experience_id` (used by nothing: 0 rows set). | These mean "newer version of the same experience". An org copy is a different relationship, so it gets its own column rather than reusing these. |
| `evidence_records`, `anchor_awards`, `experience_sessions` carry no `org_id`. Their org is the participant's (`participants.org_id`). | "Evidence stays org-scoped" is enforced by checking the participant's org, not the experience's. |
| Anchors belong to one experience (`anchors.experience_id`); after migration 006 they carry `source_anchor_id` / `root_anchor_id`. | Copying an experience copies its anchors. Whether a copied anchor continues the original's lineage decides whether skill credit carries across (open decision 3). |
| `POST /api/experiences/` sets `org_id = current_user.org_id`. A `super_admin` has no org, so anything a `super_admin` creates is already NULL-org. | That is probably where the 11 came from. Creation of a global experience should be an explicit choice, not a side effect. |

## Proposed design

### 1. Schema — migration 007

```sql
-- Where an org copy came from. Not the same thing as supersedes_experience_id.
ALTER TABLE forgerange.experiences
  ADD COLUMN source_experience_id uuid
    REFERENCES forgerange.experiences(id) ON DELETE SET NULL,
  ADD COLUMN source_experience_version integer;

CREATE INDEX ix_experiences_source ON forgerange.experiences (source_experience_id);

-- Deleting an org must not publish its experiences to everyone.
ALTER TABLE forgerange.experiences
  DROP CONSTRAINT fk_experiences_org,
  ADD CONSTRAINT fk_experiences_org
    FOREIGN KEY (org_id) REFERENCES forgerange.organizations(id)
    ON DELETE RESTRICT;
```

`source_experience_version` records which version of the global experience
the copy was taken from, so "your copy is behind the original" can be shown
later without guessing.

`RESTRICT` means an org with experiences cannot be deleted until they are
deleted, archived-and-reassigned or handed over. That is the safe default;
`CASCADE` would silently delete content and, through it, evidence.

Whether global-ness should be an explicit column instead of "NULL means
global" is open decision 2.

### 2. One place that answers "may this caller read / write this experience"

Add to `app/core/policies.py`, mirroring `_assert_can_read_target` /
`_assert_can_write_target` in `app/routes/targets.py`:

- `assert_can_read_experience(experience, user)` — global: any caller with
  the relevant read capability and an org; org-owned: same org; `super_admin`:
  always.
- `assert_can_write_experience(experience, user)` — global: `super_admin`
  only; org-owned: same org plus the write capability.

Then replace the 33 `require_same_org(exp.org_id, …)` calls by one of the two,
by what the route does. This is the bulk of the work and is mechanical; the
risk is choosing "read" where "write" was meant, so each file gets a test that
an org admin receives 403 on every write route of a global experience.

### 3. Evidence, sessions, awards: scope by participant

Every route that returns something about a *participant on* an experience
(sessions, console, completion, awards, anchor progress, evidence, experience
participants and assignments) checks **both**:

- the caller may read the experience (rule above), and
- the participant belongs to the caller's org (`require_same_org(participant.org_id, user)`),
  or the caller is that participant.

List endpoints on a global experience filter rows to the caller's org. The
`_can_view_session` shortcut for NULL-org experiences is removed.

### 4. Authoring policy and lifecycle

- `compute_authoring_policy` returns read-only facets for a global experience
  when the actor is not `super_admin`, with a reason code
  (`GLOBAL_EXPERIENCE`) and a `can_copy` flag, so the frontend offers "Copy to
  my organisation" from the policy map and not from an org comparison.
- Lifecycle transitions of a global experience are `super_admin` only.
- Per the contract's change policy this starts with golden test cases, then
  the code.
- Only an `operational` global experience is offered to orgs for play. Drafts
  stay visible to `super_admin` only.

### 5. Copy to an organisation

`POST /api/experiences/{id}/copy` — creates an org-owned experience in
`draft`, with `source_experience_id` and `source_experience_version` set, and
duplicates: frameworks, dimensions, required sensors, objectives, mode
overlays, anchors with their rules and context requirements. It does not copy
sessions, participants, assignments, evidence or awards. Target bindings point
at the same targets (global targets stay shared; nothing is cloned).

The copy is independent from then on. No automatic sync from the original.

### 6. Listing

`GET /api/experiences/` returns own-org plus global for org users (as targets
do), with a field that says which is which. The frontend must not infer it
from `org_id`.

## Order of work

1. Decide the fate of the 11 existing NULL-org drafts (open decision 1) and
   clean them up. Until then, do not ship step 3.
2. Migration 007 (schema only). Old code keeps working with the new
   columns. The one behaviour change is that deleting an org which still
   owns experiences is refused; check `DELETE /api/organizations/{id}`
   returns a clear error for that before applying.
3. Policy helpers + route sweep for writes (global = `super_admin` only).
   Safe to ship alone: it only tightens.
4. Participant-scoped checks on session/evidence/award routes, and removal of
   the `_can_view_session` shortcut. Also only tightens.
5. Open reads of global experiences to org users; listing; authoring policy.
6. Copy endpoint.
7. Frontend: global badge, read-only authoring view, copy action.

Steps 3 and 4 before 5 is the point of the ordering: nothing becomes visible
across orgs until everything that could leak is already closed.

## Tests that define done

- Org admin: can read an operational global experience, gets 403 on every
  write route (experience, facets, anchors, rules, context requirements,
  lifecycle).
- Two orgs each run sessions on the same global experience; an instructor in
  org A gets 404 for org B's session, console, completion, awards, evidence
  and participant rows, and list endpoints return only org A's.
- Copy: produces a draft in the caller's org with lineage set, all facets and
  anchors duplicated, no sessions or awards; editing the copy leaves the
  original unchanged.
- Deleting an org that owns an experience is refused by the database.
- A draft global experience is not listed for org users.

## Open decisions

1. **The 11 existing NULL-org drafts.** Delete them, or assign each to an
   org? They have no anchors, sessions or evidence. Recommendation: delete
   after you have looked at the list.
2. **NULL means global, or an explicit flag?** NULL matches targets and needs
   no new column, but "missing org" and "deliberately global" stay the same
   value, which is how the 11 came about. Recommendation: keep NULL to match
   targets, and make creation explicit (`super_admin` must pass
   `global: true`; the API never falls back to NULL).
3. **Does skill credit carry from a global experience to an org's copy?**
   If copied anchors keep the original's `root_anchor_id`, a participant who
   earned an anchor on the global experience is not credited again on the
   copy (same rule as anchor versions). If copies start new lineages, they
   are. Recommendation: new lineage — an org copy can be edited into
   something different, and the two are separate experiences to a
   participant — with `source_anchor_id` left NULL and the link kept at
   experience level only.
4. **Who may copy.** Org `admin` only, or also `instructor` (who already has
   `content:write`)?
5. **Global events.** Not covered here. An event that spans orgs raises the
   same scoping questions for scoreboards and is a separate plan.
