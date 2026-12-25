# app/routes/paths.py
#
# Paths (migration 030): an ordered set of steps with a story, one layer above
# content packs. Students see where they (or their team) are, what is done and
# what is next. Teachers load paths from the learn repo, read the teacher-only
# notes, and mark steps passed for a team. The service checker will do that
# marking for Build tiers later; ForgeRange only shows the result.

from __future__ import annotations

from datetime import date, datetime, timezone
from uuid import UUID

import csv
import io

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from sqlalchemy.orm import Session

from app.core.capabilities import has_capability, resolve_nav_capabilities
from app.core.policies import assert_has_capability
from app.core.security import get_current_user
from app.db import get_db
from app.models import RangeAsset, Team, TeamAsset, TeamMember
from app.models.learn import ContentPack, LearnAttempt
from app.models.path import ContentPath, PathSignoff, PathTaskTick, PathTeamState
from app.models.practice import PracticeRun
from app.models.proxmox_signin import ProxmoxSignin
from app.schemas.paths import (
    PathActiveIn,
    PathDetailOut,
    PathDocOut,
    PathGuideOut,
    PathLoadIn,
    PathLoadOut,
    PathLoadProblemOut,
    PathRefOut,
    PathStepOut,
    PathSummaryOut,
    PathServiceOut,
    PathServicesOut,
    PathServiceTeamOut,
    PathTaskOut,
    PathTeamRowOut,
    PathTeamsOut,
    PathProgressOut,
    ProgressCellOut,
    ProgressServicesOut,
    ProgressTeamOut,
    SignoffCellOut,
    SignoffIn,
    TaskTickIn,
    TeamStateAllIn,
    TeamStateIn,
)
from app.services import checker_feed, checker_live
from app.services.learn import library
from app.services.paths import progress
from app.services.paths.docs import for_students
from app.services.paths.reader import MAX_ARCHIVE_BYTES, PathArchiveError, read_paths
from app.services.team_equipment import is_platform_admin, seat_of

router = APIRouter(prefix="/api/paths", tags=["Paths"])

LAB = "lab"


# ------------------------------------------------------------ helpers

def _caps(user) -> set[str]:
    return resolve_nav_capabilities(user=user, org_id=getattr(user, "org_id", None))


def _need(user, capability: str) -> None:
    assert_has_capability(user=user, capability=capability, org_id=getattr(user, "org_id", None))


def _is_teacher(user) -> bool:
    """Teachers read the teacher notes and see hidden paths: the people who
    can see a school's teams (instructors, admins)."""
    return has_capability(_caps(user), "teams:read")


def _path_or_404(db: Session, path_id: UUID, user) -> ContentPath:
    path = db.get(ContentPath, path_id)
    if path is None or (not path.active and not _is_teacher(user)):
        raise HTTPException(status_code=404, detail="No such path")
    return path


def _summary(path: ContentPath, passed: int = 0) -> PathSummaryOut:
    return PathSummaryOut(
        id=path.id, key=path.path_key, title=path.title, summary=path.summary, version=path.version,
        unit=path.unit, steps=len(path.steps or []), passed=passed, active=path.active,
        publisher=path.publisher or "", authors=path.authors or [], license=path.license or "",
        released=path.released, source_ref=path.source_ref or "", loaded_at=path.loaded_at,
    )


def _my_teams(db: Session, user_id) -> list[Team]:
    return (db.query(Team).join(TeamMember, TeamMember.team_id == Team.id)
            .filter(TeamMember.user_id == user_id).order_by(Team.name.asc()).all())


def _signoffs(db: Session, path: ContentPath, *, team_id=None, user_id=None) -> dict[str, PathSignoff]:
    query = db.query(PathSignoff).filter(PathSignoff.path_id == path.id)
    if team_id is not None:
        query = query.filter(PathSignoff.team_id == team_id)
    else:
        query = query.filter(PathSignoff.user_id == user_id)
    return {row.step_id: row for row in query.all()}


def _my_team(db: Session, path: ContentPath, user) -> Team | None:
    """The team whose progress I see on a team path: the one with the most
    steps passed on this path (a student moves teams as the class regroups),
    then by name."""
    teams = _my_teams(db, getattr(user, "id", None))
    if not teams:
        return None
    counts = {t.id: len(_signoffs(db, path, team_id=t.id)) for t in teams}
    return sorted(teams, key=lambda t: (-counts[t.id], t.name.lower()))[0]


def _passed_for(db: Session, path: ContentPath, user) -> tuple[dict[str, PathSignoff], Team | None]:
    if path.unit == "team":
        team = _my_team(db, path, user)
        return (_signoffs(db, path, team_id=team.id) if team else {}), team
    return _signoffs(db, path, user_id=getattr(user, "id", None)), None


def _refs(db: Session, path: ContentPath, user) -> tuple[dict[str, PathRefOut], dict[str, PathRefOut]]:
    """Every pack key the path's steps point at, with my progress on it."""
    learn_keys = {k for s in path.steps or [] for k in s.get("learn") or []}
    lab_keys = {k for s in path.steps or [] for k in s.get("labs") or []}
    packs = {p.pack_key: p for p in db.query(ContentPack)
             .filter(ContentPack.pack_key.in_(learn_keys | lab_keys), ContentPack.active.is_(True)).all()}
    user_id = getattr(user, "id", None)

    learn: dict[str, PathRefOut] = {}
    pack_ids = [packs[k].id for k in learn_keys if k in packs and packs[k].type != LAB]
    attempts = (db.query(LearnAttempt).filter(LearnAttempt.user_id == user_id,
                                              LearnAttempt.content_pack_id.in_(pack_ids)).all()
                if pack_ids and user_id else [])
    for key in learn_keys:
        pack = packs.get(key)
        if pack is None or pack.type == LAB:
            learn[key] = PathRefOut(key=key, title=key)
            continue
        mine = [a for a in attempts if a.content_pack_id == pack.id]
        learn[key] = PathRefOut(key=key, title=pack.title, type=pack.type, id=pack.id,
                                done=any(a.done for a in mine), tried=bool(mine))

    labs: dict[str, PathRefOut] = {}
    runs = (db.query(PracticeRun).filter(PracticeRun.user_id == user_id,
                                         PracticeRun.pack_key.in_(lab_keys)).all()
            if lab_keys and user_id else [])
    for key in lab_keys:
        pack = packs.get(key)
        if pack is None or pack.type != LAB:
            labs[key] = PathRefOut(key=key, title=key, type=LAB)
            continue
        mine = [r for r in runs if r.pack_key == key]
        labs[key] = PathRefOut(key=key, title=pack.title, type=LAB, id=pack.id,
                               done=any((r.score or 0) > 0 for r in mine), tried=bool(mine))
    return learn, labs


def _doc_text(path: ContentPath, name: str | None, teacher: bool) -> str:
    text = (path.docs or {}).get(name or "", "")
    return text if teacher else for_students(text)


def _visible_guides(path: ContentPath, teacher: bool) -> list[dict]:
    return [g for g in path.guides or [] if teacher or g.get("audience") != "teachers"]


def _org_teams(db: Session, user) -> list[Team]:
    query = db.query(Team)
    if not is_platform_admin(user):
        org_id = getattr(user, "org_id", None)
        if org_id is None:
            return []
        query = query.filter(Team.org_id == org_id)
    return query.order_by(Team.name.asc()).all()


def _team_in_org(db: Session, team_id: UUID, user) -> Team:
    team = db.get(Team, team_id)
    if team is None or (not is_platform_admin(user) and team.org_id != getattr(user, "org_id", None)):
        raise HTTPException(status_code=404, detail="No such team")
    return team


def _state(db: Session, path: ContentPath, team_id) -> PathTeamState | None:
    return (db.query(PathTeamState)
            .filter(PathTeamState.path_id == path.id, PathTeamState.team_id == team_id).one_or_none())


def _seat_options(db: Session, team_id) -> list[int]:
    """The seat networks of the team's devices (Teams page equipment)."""
    assets = (db.query(RangeAsset).join(TeamAsset, TeamAsset.asset_id == RangeAsset.id)
              .filter(TeamAsset.team_id == team_id).all())
    return sorted({n for n in (seat_of(a) for a in assets) if n is not None})


def _suggested_seat(db: Session, team_id) -> int | None:
    """The team's company network when its equipment makes it plain: one seat,
    or the one seat of several that has the team's router (rt-NNN)."""
    options = _seat_options(db, team_id)
    if len(options) == 1:
        return options[0]
    routers = (db.query(RangeAsset).join(TeamAsset, TeamAsset.asset_id == RangeAsset.id)
               .filter(TeamAsset.team_id == team_id, RangeAsset.name.ilike("rt-%")).all())
    router_seats = {n for n in (seat_of(a) for a in routers) if n is not None} & set(options)
    return router_seats.pop() if len(router_seats) == 1 else None


def _seat(db: Session, path: ContentPath, team: Team | None) -> int | None:
    if team is None:
        return None
    state = _state(db, path, team.id)
    if state is not None and state.seat is not None:
        return state.seat
    return _suggested_seat(db, team.id)


def _proxmox_urls(db: Session, team: Team | None, seat: int | None) -> tuple[str | None, str | None]:
    """The team's Proxmox web page, from its equipment: the one hypervisor
    with a management address. With several, the one on the team's seat. Then
    the link that signs a student in to it, when that server has one login on."""
    if team is None:
        return None, None
    hosts = (db.query(RangeAsset).join(TeamAsset, TeamAsset.asset_id == RangeAsset.id)
             .filter(TeamAsset.team_id == team.id, RangeAsset.kind == "hypervisor",
                     RangeAsset.mgmt_address.isnot(None)).all())
    if len(hosts) > 1 and seat is not None:
        hosts = [h for h in hosts if seat_of(h) == seat] or hosts
    signin = db.get(ProxmoxSignin, hosts[0].id) if len(hosts) == 1 else None
    # The page's links must be whole addresses; the issuer is one of ours.
    link = f"{signin.issuer.rsplit('/', 1)[0]}/open/{signin.asset_id}" if signin else None
    return progress.proxmox_url([str(h.mgmt_address) for h in hosts]), link


def _ticks(db: Session, path: ContentPath, team_id) -> dict[str, dict[str, PathTaskTick]]:
    """{step id: {task id: tick}} for one team."""
    out: dict[str, dict[str, PathTaskTick]] = {}
    for tick in db.query(PathTaskTick).filter(PathTaskTick.path_id == path.id, PathTaskTick.team_id == team_id):
        out.setdefault(tick.step_id, {})[tick.task_id] = tick
    return out


def _step_tasks(path: ContentPath, step: dict) -> list[progress.Task]:
    return progress.tasks_in((path.docs or {}).get(step.get("doc") or "", ""))


def _is_member(db: Session, team_id, user) -> bool:
    return db.query(TeamMember).filter(TeamMember.team_id == team_id,
                                       TeamMember.user_id == getattr(user, "id", None)).first() is not None


def _next_open(path: ContentPath, passed: set[str], after: str | None = None) -> str | None:
    """The first step not passed (after `after`, if given)."""
    ids = [s["id"] for s in path.steps or []]
    start = ids.index(after) + 1 if after in ids else 0
    return next((i for i in ids[start:] if i not in passed), None)


def _up_next(steps: list[PathStepOut]) -> str | None:
    """The step after the last one signed off, when the teacher has not set
    a "working on" step. A class that starts at Tier 2 never signs off Tiers
    0 and 1, so "the first step not passed" would point back at Tier 0."""
    last = max((i for i, s in enumerate(steps) if s.passed), default=-1)
    later = next((s.id for s in steps[last + 1:] if not s.passed), None)
    return later or next((s.id for s in steps if not s.passed), None)


# ------------------------------------------------------------ students and teachers

@router.get("", response_model=list[PathSummaryOut])
def list_paths(db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Every path on the server (teachers also see hidden ones), with how
    many steps my team (or I) passed."""
    query = db.query(ContentPath)
    if not _is_teacher(user):
        query = query.filter(ContentPath.active.is_(True))
    out = []
    for path in query.order_by(ContentPath.title.asc()).all():
        passed, _ = _passed_for(db, path, user)
        out.append(_summary(path, len(passed)))
    return out


@router.get("/{path_id}", response_model=PathDetailOut)
def get_path(path_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    path = _path_or_404(db, path_id, user)
    teacher = _is_teacher(user)
    passed, team = _passed_for(db, path, user)
    learn, labs = _refs(db, path, user)
    ticks = _ticks(db, path, team.id) if team else {}
    state = _state(db, path, team.id) if team else None
    steps = []
    for step in path.steps or []:
        sign = passed.get(step["id"])
        done = ticks.get(step["id"], {})
        steps.append(PathStepOut(
            id=step["id"], title=step["title"], phase=step.get("phase") or "",
            learn=[learn[k] for k in step.get("learn") or []],
            labs=[labs[k] for k in step.get("labs") or []],
            passed=sign is not None, passed_at=sign.signed_at if sign else None, note=sign.note if sign else "",
            tasks=[PathTaskOut(id=t.id, title=t.title, done=t.id in done,
                               done_at=done[t.id].done_at if t.id in done else None)
                   for t in _step_tasks(path, step)],
        ))
    guides = _visible_guides(path, teacher)
    doc_files = {s["doc"]: s["id"] for s in path.steps or []}
    doc_files.update({g["doc"]: g["id"] for g in guides})
    out = _summary(path, len(passed)).model_dump()
    return PathDetailOut(
        **out,
        intro=_doc_text(path, path.intro_doc, teacher) if path.intro_doc else "",
        step_list=steps,
        guides=[PathGuideOut(id=g["id"], title=g["title"], audience=g.get("audience", "everyone")) for g in guides],
        team_id=team.id if team else None, team_name=team.name if team else None,
        next_step=(state.current_step if state and state.current_step else _up_next(steps)),
        current_step=state.current_step if state else None,
        seat=_seat(db, path, team),
        teacher=teacher, doc_files=doc_files,
    )


@router.get("/{path_id}/docs/{doc_id}", response_model=PathDocOut)
def get_doc(path_id: UUID, doc_id: str, team_id: UUID | None = None, db: Session = Depends(get_db),
            user=Depends(get_current_user)):
    """One step's or guide's Markdown ("intro" for the path's own), with the
    reader's team's own addresses filled in. Teachers pass team_id to see a
    team's copy."""
    path = _path_or_404(db, path_id, user)
    teacher = _is_teacher(user)
    team = None
    if team_id is not None and teacher:
        team = _team_in_org(db, team_id, user)
    elif path.unit == "team" and not teacher:
        _, team = _passed_for(db, path, user)
    seat = _seat(db, path, team)
    name = team.name if team else None
    pve, pve_link = _proxmox_urls(db, team, seat)

    def shaped(doc: str | None) -> str:
        return progress.fill(_doc_text(path, doc, teacher), seat=seat, team_name=name, proxmox_url=pve,
                             proxmox_link=pve_link)

    if doc_id == "intro" and path.intro_doc:
        return PathDocOut(id="intro", title=path.title, markdown=shaped(path.intro_doc), seat=seat, team_name=name)
    for item in list(path.steps or []) + _visible_guides(path, teacher):
        if item["id"] == doc_id:
            return PathDocOut(id=doc_id, title=item["title"], markdown=shaped(item["doc"]), seat=seat,
                              team_name=name)
    raise HTTPException(status_code=404, detail="No such step or guide")


@router.put("/{path_id}/tasks", response_model=PathTaskOut)
def tick_task(path_id: UUID, body: TaskTickIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Mark one build task (S1, N2...) done or not done for a team. Students
    tick their own team's; teachers any team in their organization."""
    path = _path_or_404(db, path_id, user)
    if path.unit != "team":
        raise HTTPException(status_code=422, detail="This path is not done in teams.")
    team = _team_in_org(db, body.team_id, user)
    if not _is_member(db, team.id, user):
        _need(user, "teams:write")
    step = next((s for s in path.steps or [] if s["id"] == body.step_id), None)
    if step is None:
        raise HTTPException(status_code=422, detail="That path has no such step.")
    task = next((t for t in _step_tasks(path, step) if t.id == body.task_id), None)
    if task is None:
        raise HTTPException(status_code=422, detail="That step has no such task.")
    row = (db.query(PathTaskTick).filter(PathTaskTick.path_id == path.id, PathTaskTick.team_id == team.id,
                                         PathTaskTick.step_id == step["id"], PathTaskTick.task_id == task.id)
           .one_or_none())
    if body.done and row is None:
        row = PathTaskTick(path_id=path.id, team_id=team.id, step_id=step["id"], task_id=task.id,
                           done_by=getattr(user, "id", None), done_at=datetime.now(timezone.utc))
        db.add(row)
    elif not body.done and row is not None:
        db.delete(row)
        row = None
    db.commit()
    return PathTaskOut(id=task.id, title=task.title, done=row is not None, done_at=row.done_at if row else None)


# ------------------------------------------------------------ teachers: sign-offs

@router.get("/{path_id}/teams", response_model=PathTeamsOut)
def path_teams(path_id: UUID, class_id: UUID | None = None, db: Session = Depends(get_db),
               user=Depends(get_current_user)):
    """Every team I can see, and the steps each has passed."""
    _need(user, "teams:read")
    path = _path_or_404(db, path_id, user)
    teams = [t for t in _org_teams(db, user) if class_id is None or t.class_id == class_id]
    rows = (db.query(PathSignoff).filter(PathSignoff.path_id == path.id,
                                         PathSignoff.team_id.in_([t.id for t in teams])).all()
            if teams else [])
    order = {s["id"]: n for n, s in enumerate(path.steps or [])}
    out = [_team_row(db, path, team, [r for r in rows if r.team_id == team.id], order) for team in teams]
    return PathTeamsOut(steps=[PathGuideOut(id=s["id"], title=s["title"]) for s in path.steps or []], teams=out)


# ------------------------------------------------------------ tier progress (grading evidence)
# One row per team: when each tier was signed off, how many of its tasks the team ticked and
# when, and what the service checker last found. Evidence for the teacher, never a grade.

def _parse_time(text) -> datetime | None:
    if not text:
        return None
    try:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None


def _checker_entries() -> tuple[str, str | None, list[dict]]:
    """("off" | "ok" | "error", error text, every team entry the checker has)."""
    if not checker_feed.configured():
        return "off", None, []
    try:
        entries = checker_live.live()["entries"]
    except checker_feed.CheckerError as err:
        return "error", str(err), []
    return "ok", None, [e for e in entries if not e.get("cell")]


def _team_services(entries: list[dict], team_name: str) -> ProgressServicesOut | None:
    mine = [e for e in entries if e.get("team") == team_name]
    if not mine:
        return None
    times = [t for t in (_parse_time(e.get("checked_at")) for e in mine) if t]
    return ProgressServicesOut(
        up=sum(1 for e in mine if e.get("state") == "up"),
        total=len(mine),
        regressed=sum(1 for e in mine if e.get("regressed")),
        checked_at=max(times) if times else None,
    )


def _progress_team(db: Session, path: ContentPath, team: Team, entries: list[dict]) -> ProgressTeamOut:
    signed = _signoffs(db, path, team_id=team.id)
    ticks = _ticks(db, path, team.id)
    state = _state(db, path, team.id)
    cells: list[ProgressCellOut] = []
    activity: list[datetime] = []
    for step in path.steps or []:
        sid = step["id"]
        tasks = _step_tasks(path, step)
        task_ids = {t.id for t in tasks}
        mine = [t for tid, t in ticks.get(sid, {}).items() if tid in task_ids]
        times = sorted(t.done_at for t in mine)
        row = signed.get(sid)
        cells.append(ProgressCellOut(
            step_id=sid,
            signed_at=row.signed_at if row else None,
            ticks_done=len(mine),
            ticks_total=len(tasks),
            first_tick_at=times[0] if times else None,
            last_tick_at=times[-1] if times else None,
        ))
        activity.extend(times)
        if row:
            activity.append(row.signed_at)
    return ProgressTeamOut(
        team_id=team.id, name=team.name, class_id=team.class_id,
        current_step=state.current_step if state else None,
        passed=sum(1 for c in cells if c.signed_at),
        cells=cells,
        last_activity_at=max(activity) if activity else None,
        services=_team_services(entries, team.name),
    )


def _progress(db: Session, path: ContentPath, user, class_id: UUID | None) -> PathProgressOut:
    teams = [t for t in _org_teams(db, user) if class_id is None or t.class_id == class_id]
    checker, error, entries = _checker_entries()
    return PathProgressOut(
        steps=[PathGuideOut(id=s["id"], title=s["title"]) for s in path.steps or []],
        teams=[_progress_team(db, path, team, entries) for team in teams],
        checker=checker, checker_error=error,
    )


@router.get("/{path_id}/progress", response_model=PathProgressOut)
def path_progress(path_id: UUID, class_id: UUID | None = None, db: Session = Depends(get_db),
                  user=Depends(get_current_user)):
    """Every team's progress along the path, with dates, for the teacher's chart."""
    _need(user, "teams:read")
    path = _path_or_404(db, path_id, user)
    return _progress(db, path, user, class_id)


def _when(value: datetime | None) -> str:
    return value.isoformat(timespec="minutes") if value else ""


@router.get("/{path_id}/progress.csv")
def path_progress_csv(path_id: UUID, class_id: UUID | None = None, db: Session = Depends(get_db),
                      user=Depends(get_current_user)):
    """The same, one line per team x step, for a spreadsheet."""
    _need(user, "teams:read")
    path = _path_or_404(db, path_id, user)
    data = _progress(db, path, user, class_id)
    titles = {s.id: s.title for s in data.steps}
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["team", "step", "title", "signed_off", "tasks_done", "tasks_total",
                     "first_tick", "last_tick", "current_step"])
    for team in data.teams:
        for cell in team.cells:
            writer.writerow([team.name, cell.step_id, titles.get(cell.step_id, ""), _when(cell.signed_at),
                             cell.ticks_done, cell.ticks_total, _when(cell.first_tick_at),
                             _when(cell.last_tick_at), "yes" if team.current_step == cell.step_id else ""])
    name = (path.path_key or "path") + "-progress.csv"
    return Response(content=out.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


def _team_row(db: Session, path: ContentPath, team: Team, rows: list[PathSignoff] | None = None,
              order: dict[str, int] | None = None) -> PathTeamRowOut:
    """One team's line on the teacher's grid: sign-offs, company network,
    the step it is on and how many of that step's tasks it ticked."""
    if order is None:
        order = {s["id"]: n for n, s in enumerate(path.steps or [])}
    if rows is None:
        rows = list(_signoffs(db, path, team_id=team.id).values())
    cells = sorted((r for r in rows if r.step_id in order), key=lambda r: order[r.step_id])
    state = _state(db, path, team.id)
    current = state.current_step if state and state.current_step else None
    done = total = 0
    if current:
        step = next((s for s in path.steps or [] if s["id"] == current), None)
        tasks = _step_tasks(path, step) if step else []
        ticked = _ticks(db, path, team.id).get(current, {})
        total = len(tasks)
        done = sum(1 for t in tasks if t.id in ticked)
    return PathTeamRowOut(
        team_id=team.id, name=team.name, class_id=team.class_id,
        passed=[SignoffCellOut(step_id=r.step_id, signed_at=r.signed_at, note=r.note or "") for r in cells],
        seat=state.seat if state else None, suggested_seat=_suggested_seat(db, team.id),
        seat_options=_seat_options(db, team.id), current_step=current, tasks_done=done, tasks_total=total,
    )


@router.put("/{path_id}/team-state", response_model=PathTeamRowOut)
def set_team_state(path_id: UUID, body: TeamStateIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Set a team's company network and/or the step it is working on. Only
    the fields sent change; null clears one."""
    _need(user, "teams:write")
    path = _path_or_404(db, path_id, user)
    team = _team_in_org(db, body.team_id, user)
    sent = body.model_fields_set
    if "current_step" in sent and body.current_step is not None and \
            body.current_step not in {s["id"] for s in path.steps or []}:
        raise HTTPException(status_code=422, detail="That path has no such step.")
    state = _state(db, path, team.id)
    if state is None:
        state = PathTeamState(path_id=path.id, team_id=team.id)
        db.add(state)
    if "seat" in sent:
        state.seat = body.seat
    if "current_step" in sent:
        state.current_step = body.current_step
    state.updated_by = getattr(user, "id", None)
    state.updated_at = datetime.now(timezone.utc)
    db.commit()
    return _team_row(db, path, team)


@router.put("/{path_id}/team-state/all", response_model=PathTeamsOut)
def set_every_team(path_id: UUID, body: TeamStateAllIn, db: Session = Depends(get_db),
                   user=Depends(get_current_user)):
    """Put every team I can see (or one class's) on the same step. Teams with
    no company network set get the one their equipment suggests."""
    _need(user, "teams:write")
    path = _path_or_404(db, path_id, user)
    if body.current_step not in {s["id"] for s in path.steps or []}:
        raise HTTPException(status_code=422, detail="That path has no such step.")
    now = datetime.now(timezone.utc)
    for team in _org_teams(db, user):
        if body.class_id is not None and team.class_id != body.class_id:
            continue
        state = _state(db, path, team.id)
        if state is None:
            state = PathTeamState(path_id=path.id, team_id=team.id)
            db.add(state)
        if state.seat is None:
            state.seat = _suggested_seat(db, team.id)
        state.current_step = body.current_step
        state.updated_by = getattr(user, "id", None)
        state.updated_at = now
    db.commit()
    return path_teams(path_id, body.class_id, db, user)


@router.get("/{path_id}/services", response_model=PathServicesOut)
def path_services(path_id: UUID, class_id: UUID | None = None, db: Session = Depends(get_db),
                  user=Depends(get_current_user)):
    """For the service checker: every team x service x address its passed
    steps registered, and since when. A step's sign-off is that service's
    round 0: from then on it is scored. Teams with no company network list
    their services with address null."""
    _need(user, "teams:read")
    path = _path_or_404(db, path_id, user)
    teams = [t for t in _org_teams(db, user) if class_id is None or t.class_id == class_id]
    out = []
    for team in teams:
        signs = _signoffs(db, path, team_id=team.id)
        seat = _seat(db, path, team)
        found = progress.services_after(path.steps or [], set(signs))
        services = [
            PathServiceOut(
                id=sid, title=reg.service.get("title") or sid, address_template=reg.service["address"],
                address=progress.address(reg.service["address"], seat), ports=list(reg.service.get("ports") or []),
                source=reg.service.get("from", "grey"), ping=bool(reg.service.get("ping", True)),
                step_id=reg.first_step, changed_in=reg.last_step, since=signs[reg.first_step].signed_at,
            )
            for sid, reg in found.items()
        ]
        out.append(PathServiceTeamOut(team_id=team.id, name=team.name, class_id=team.class_id, seat=seat,
                                      services=services))
    return PathServicesOut(path_key=path.path_key, version=path.version, teams=out)


@router.put("/{path_id}/signoffs", response_model=PathTeamRowOut)
def set_signoff(path_id: UUID, body: SignoffIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Mark one step passed (or not) for a team."""
    _need(user, "teams:write")
    path = _path_or_404(db, path_id, user)
    if body.step_id not in {s["id"] for s in path.steps or []}:
        raise HTTPException(status_code=422, detail="That path has no such step.")
    team = db.get(Team, body.team_id)
    if team is None or (not is_platform_admin(user) and team.org_id != getattr(user, "org_id", None)):
        raise HTTPException(status_code=404, detail="No such team")
    row = (db.query(PathSignoff).filter(PathSignoff.path_id == path.id, PathSignoff.team_id == team.id,
                                        PathSignoff.step_id == body.step_id).one_or_none())
    if body.passed:
        if row is None:
            row = PathSignoff(path_id=path.id, team_id=team.id, step_id=body.step_id)
            db.add(row)
        row.note = body.note.strip()
        row.signed_by = getattr(user, "id", None)
        row.signed_at = datetime.now(timezone.utc)
    elif row is not None:
        db.delete(row)
    db.flush()
    # Passing the step the team is on moves it to the next open one.
    state = _state(db, path, team.id)
    if body.passed and state is not None and state.current_step == body.step_id:
        passed = set(_signoffs(db, path, team_id=team.id))
        state.current_step = _next_open(path, passed, after=body.step_id)
        state.updated_by = getattr(user, "id", None)
        state.updated_at = datetime.now(timezone.utc)
    db.commit()
    return _team_row(db, path, team)


# ------------------------------------------------------------ teachers: loading paths

def _origin(path: ContentPath) -> str | None:
    if path.source != "github":
        return None
    return path.source_ref.split("@", 1)[0] if "@" in (path.source_ref or "") else library.default_repo()


def _load(db: Session, data: bytes, source: str, source_ref: str, user) -> PathLoadOut:
    try:
        found = read_paths(data)
    except PathArchiveError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    from_repo = source_ref.split("@", 1)[0] if source == "github" and "@" in source_ref else None
    loaded, problems = [], []
    now = datetime.now(timezone.utc)
    for parsed in found:
        if parsed.errors:
            problems.append(PathLoadProblemOut(key=parsed.key, errors=parsed.errors[:20]))
            continue
        row = db.query(ContentPath).filter(ContentPath.path_key == parsed.key).one_or_none()
        if row is not None and from_repo and _origin(row) and _origin(row).lower() != from_repo.lower():
            problems.append(PathLoadProblemOut(
                key=parsed.key, errors=[f"Already loaded from {_origin(row)}, so not replaced."]))
            continue
        if row is None:
            row = ContentPath(path_key=parsed.key)
            db.add(row)
        meta = parsed.meta
        row.title = meta["title"]
        row.summary = meta["summary"]
        row.version = meta["version"]
        row.unit = meta.get("unit", "team")
        row.intro_doc = meta.get("intro")
        row.steps = parsed.steps
        row.guides = parsed.guides
        row.docs = parsed.docs
        row.authors = list(meta.get("authors") or [])
        row.publisher = meta.get("publisher") or ""
        row.license = meta.get("license") or ""
        row.released = date.fromisoformat(meta["released"]) if meta.get("released") else None
        row.changes = list(meta.get("changes") or [])
        row.source = source
        row.source_ref = source_ref[:200]
        row.active = True
        row.loaded_by = getattr(user, "id", None)
        row.loaded_at = now
        db.flush()
        loaded.append(row)
    db.commit()
    return PathLoadOut(source_ref=source_ref, loaded=[_summary(p) for p in loaded], problems=problems)


@router.post("/library/load", response_model=PathLoadOut)
def load_from_github(body: PathLoadIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Load every path in a release (or branch) of a Content library source."""
    _need(user, "content:write")
    repo = library.known_repo(db, body.repo)
    data = library.download(body.ref, repo)
    return _load(db, data, "github", f"{repo}@{body.ref}", user)


@router.post("/library/upload", response_model=PathLoadOut)
async def load_from_upload(file: UploadFile = File(...), db: Session = Depends(get_db),
                           user=Depends(get_current_user)):
    """Offline: the same, from a release zip carried over."""
    _need(user, "content:write")
    data = await file.read(MAX_ARCHIVE_BYTES + 1)
    if len(data) > MAX_ARCHIVE_BYTES:
        raise HTTPException(status_code=413, detail="That zip is too big.")
    name = (file.filename or "upload.zip").rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    return _load(db, data, "upload", name, user)


@router.put("/{path_id}/active", response_model=PathSummaryOut)
def set_active(path_id: UUID, body: PathActiveIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Hide a path from students (sign-offs are kept) or show it again."""
    _need(user, "content:write")
    path = _path_or_404(db, path_id, user)
    path.active = body.active
    db.commit()
    return _summary(path)
