# Paths

A path is an ordered set of steps with a story, like the learning paths students know from other
training sites. The first one is the company ladder (learn repo, `paths/company-ladder/`): each team
builds and defends its own company over eleven tiers.

## What ForgeRange does with a path

- **Loads it** from the learn repo (a release or branch) or a zip: Paths > Load paths, or
  `POST /api/paths/library/load` / `/library/upload` (`content:write`). The file format is in the
  learn repo's `paths/README.md`; the reader is `app/services/paths/reader.py` (stdlib only).
  A path is its own object type (`content_paths`, migration 030), not a pack.
- **Shows it** at `/paths` and `/paths/{id}`: steps in order, each with its guide page, the Learn
  packs to do first and the Practice labs to try, with the student's own progress on each.
  Nothing is locked. "Up next" is the first step not signed off.
- **Hides teacher text from students.** A section headed "Instructor notes" or "Teacher notes"
  is removed before a student gets a page (`app/services/paths/docs.py`); guides with audience
  `teachers` are not listed for students. Pages render with a small Markdown reader that never
  inserts HTML (`components/paths/Markdown.tsx`).
- **Sign-offs.** A step is passed when a teacher signs it off (`path_signoffs`): per team on a
  `team` path, per student on a `student` path. Teachers (`teams:read`) see a grid of teams by
  steps; ticking a box needs `teams:write`. A student on several teams (the class regroups) sees
  the team with the most steps passed.

## What it does not do (yet)

- **Build steps are signed off by hand.** The service checker (four-level checks, 15-minute
  rounds), the red cell and ClassCoin production stay separate modules; once the checker exists
  it can sign steps off, and ForgeRange only shows its results.
- No events on a path, no per-student sign-off grid UI for `student` paths (the API takes
  `team_id` only today).
