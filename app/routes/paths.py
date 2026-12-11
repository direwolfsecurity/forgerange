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

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.capabilities import has_capability, resolve_nav_capabilities
from app.core.policies import assert_has_capability
from app.core.security import get_current_user
from app.db import get_db
from app.models import Team, TeamMember
from app.models.learn import ContentPack, LearnAttempt
from app.models.path import ContentPath, PathSignoff
from app.models.practice import PracticeRun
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
    PathTeamRowOut,
    PathTeamsOut,
    SignoffCellOut,
    SignoffIn,
)
from app.services.learn import library
from app.services.paths.docs import for_students
from app.services.paths.reader import MAX_ARCHIVE_BYTES, PathArchiveError, read_paths
from app.services.team_equipment import is_platform_admin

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
    steps = []
    for step in path.steps or []:
        sign = passed.get(step["id"])
        steps.append(PathStepOut(
            id=step["id"], title=step["title"], phase=step.get("phase") or "",
            learn=[learn[k] for k in step.get("learn") or []],
            labs=[labs[k] for k in step.get("labs") or []],
            passed=sign is not None, passed_at=sign.signed_at if sign else None, note=sign.note if sign else "",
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
        next_step=next((s.id for s in steps if not s.passed), None),
        teacher=teacher, doc_files=doc_files,
    )


@router.get("/{path_id}/docs/{doc_id}", response_model=PathDocOut)
def get_doc(path_id: UUID, doc_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """One step's or guide's Markdown ("intro" for the path's own)."""
    path = _path_or_404(db, path_id, user)
    teacher = _is_teacher(user)
    if doc_id == "intro" and path.intro_doc:
        return PathDocOut(id="intro", title=path.title, markdown=_doc_text(path, path.intro_doc, teacher))
    for item in list(path.steps or []) + _visible_guides(path, teacher):
        if item["id"] == doc_id:
            return PathDocOut(id=doc_id, title=item["title"], markdown=_doc_text(path, item["doc"], teacher))
    raise HTTPException(status_code=404, detail="No such step or guide")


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
    out = []
    for team in teams:
        cells = sorted((r for r in rows if r.team_id == team.id and r.step_id in order),
                       key=lambda r: order[r.step_id])
        out.append(PathTeamRowOut(team_id=team.id, name=team.name, class_id=team.class_id,
                                  passed=[SignoffCellOut(step_id=r.step_id, signed_at=r.signed_at, note=r.note or "")
                                          for r in cells]))
    return PathTeamsOut(steps=[PathGuideOut(id=s["id"], title=s["title"]) for s in path.steps or []], teams=out)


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
    db.commit()
    order = {s["id"]: n for n, s in enumerate(path.steps or [])}
    cells = sorted(_signoffs(db, path, team_id=team.id).values(), key=lambda r: order.get(r.step_id, 999))
    return PathTeamRowOut(team_id=team.id, name=team.name, class_id=team.class_id,
                          passed=[SignoffCellOut(step_id=r.step_id, signed_at=r.signed_at, note=r.note or "")
                                  for r in cells if r.step_id in order])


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
