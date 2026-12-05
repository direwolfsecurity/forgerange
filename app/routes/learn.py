# app/routes/learn.py
#
# Learn (migration 020): browser activities from the learn repo.
# PCAP exercises (migration 021) have their own routes in learn_pcap.py,
# network maps (migration 023) theirs in learn_netmap.py, the packet
# builder (also 023) in learn_packets.py.
#
# Who may do what:
#   - the Content library (see, check a release, upload a zip, load, hide):
#     content:read to see it, content:write to change it (instructors,
#     admins). Packs are for the whole server.
#   - play a pack and keep your own attempts: anyone signed in. A pack can
#     be redone as often as a student likes; every try is kept.
#   - see students' progress: teams:read in the school (instructors, admins)

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.core.capabilities import has_capability, resolve_nav_capabilities
from app.core.policies import assert_has_capability
from app.core.security import get_current_user
from app.db import get_db
from app.models import User
from app.models.enums import RoleType
from app.models.learn import ContentPack, LearnAttempt
from app.models.school_class import ClassMember, SchoolClass
from app.schemas.learn import (
    AttemptOut,
    AttemptUpdateIn,
    CardOut,
    CheckIn,
    LearnPackDetailOut,
    LatestOut,
    LearnPackOut,
    LibraryOut,
    LibraryPackOut,
    LoadIn,
    MyStatsOut,
    PackActiveIn,
    PreviewOut,
    ProgressCellOut,
    ProgressOut,
    ProgressPackOut,
    ProgressRowOut,
    ReleaseOut,
    SourceIn,
    SourceOut,
)
from app.services.learn import library
from app.services.learn.attempts import score
from app.services.learn.packs import MAX_ARCHIVE_BYTES
from app.services.learn.netmap.model import TAG as NETMAP_TAG
from app.services.learn.packets.builder import TAG as PACKETS_TAG
from app.services.learn.pcap.exercise import random_seed
from app.services.learn.pcap.registry import scenario_for
from app.services.learn.pcap.scenarios import ScenarioError
from app.services.team_equipment import is_platform_admin

router = APIRouter(prefix="/api/learn", tags=["Learn"])

# Practice labs come through the same Content library but are played on the
# Practice page (app/routes/practice.py), never under Learn.
NOT_LEARN = "lab"


# ------------------------------------------------------------ helpers

def _caps(user) -> set[str]:
    return resolve_nav_capabilities(user=user, org_id=getattr(user, "org_id", None))


def _need(user, capability: str) -> None:
    assert_has_capability(user=user, capability=capability, org_id=getattr(user, "org_id", None))


def _pack_or_404(db: Session, pack_id: UUID, user, *, include_hidden: bool = False) -> ContentPack:
    pack = db.get(ContentPack, pack_id)
    if pack is None or pack.type == NOT_LEARN or (
            not pack.active and not (include_hidden and has_capability(_caps(user), "content:read"))):
        raise HTTPException(status_code=404, detail="No such activity")
    return pack


def _attempt_out(a: LearnAttempt) -> AttemptOut:
    return AttemptOut(
        id=a.id, pack_id=a.content_pack_id, pack_version=a.pack_version, answers=a.answers or {},
        total=a.total, seen=a.seen, known=a.known, score=a.score, done=a.done,
        started_at=a.started_at, finished_at=a.finished_at,
    )


def _my_stats(attempts: list[LearnAttempt]) -> MyStatsOut:
    """attempts: newest first."""
    finished = sorted((a for a in attempts if a.done), key=lambda a: a.finished_at, reverse=True)
    open_attempt = next((a for a in attempts if not a.done), None)
    return MyStatsOut(
        tries=len(finished),
        best=max((a.score for a in finished), default=None),
        latest=finished[0].score if finished else None,
        done=bool(finished),
        open_attempt_id=open_attempt.id if open_attempt else None,
        open_seen=open_attempt.seen if open_attempt else 0,
        open_total=open_attempt.total if open_attempt else 0,
        last_played_at=max((a.updated_at or a.started_at for a in attempts), default=None),
    )


def _credits(pack: ContentPack) -> dict:
    return {"publisher": pack.publisher or "", "authors": pack.authors or [], "license": pack.license or "",
            "released": pack.released}


def _pack_out(pack: ContentPack, mine: MyStatsOut) -> LearnPackOut:
    return LearnPackOut(
        id=pack.id, key=pack.pack_key, type=pack.type, title=pack.title, summary=pack.summary,
        version=pack.version, level=pack.level, minutes=pack.minutes, items=pack.item_count,
        frameworks=pack.frameworks or [], tags=pack.tags or [],
        added_at=pack.created_at, updated_at=pack.loaded_at, mine=mine, **_credits(pack),
    )


# ------------------------------------------------------------ Content library

@router.get("/library", response_model=LibraryOut)
def get_library(db: Session = Depends(get_db), user=Depends(get_current_user)):
    _need(user, "content:read")
    packs = db.query(ContentPack).order_by(ContentPack.title.asc()).all()
    counts = dict(
        db.query(LearnAttempt.content_pack_id, func.count()).group_by(LearnAttempt.content_pack_id).all()
    )
    students = dict(
        db.query(LearnAttempt.content_pack_id, func.count(func.distinct(LearnAttempt.user_id)))
        .group_by(LearnAttempt.content_pack_id).all()
    )
    names = {u.id: u.username for u in db.query(User).filter(User.id.in_([p.loaded_by for p in packs if p.loaded_by]))}
    return LibraryOut(
        repo=settings.LEARN_REPO,
        sources=library.sources(db),
        can_manage=has_capability(_caps(user), "content:write"),
        packs=[
            LibraryPackOut(
                id=p.id, key=p.pack_key, type=p.type, title=p.title, summary=p.summary, version=p.version,
                level=p.level, minutes=p.minutes, items=p.item_count, frameworks=p.frameworks or [],
                tags=p.tags or [], active=p.active, source=p.source, source_ref=p.source_ref,
                loaded_at=p.loaded_at, loaded_by=names.get(p.loaded_by),
                students=students.get(p.id, 0), attempts=counts.get(p.id, 0), **_credits(p),
            )
            for p in packs
        ],
    )


@router.get("/library/sources", response_model=list[SourceOut])
def list_sources(db: Session = Depends(get_db), user=Depends(get_current_user)):
    _need(user, "content:read")
    return library.sources(db)


@router.post("/library/sources", response_model=SourceOut, status_code=201)
def add_source(body: SourceIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Add a public GitHub repo of packs (a teacher's fork, a school's own)."""
    _need(user, "content:write")
    return library.add_source(db, body.repo, user.id)


@router.delete("/library/sources/{owner}/{name}", status_code=204)
def remove_source(owner: str, name: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Packs already loaded from it stay, with everyone's progress."""
    _need(user, "content:write")
    library.remove_source(db, f"{owner}/{name}")


@router.get("/library/releases", response_model=list[ReleaseOut])
def list_releases(repo: str | None = None, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _need(user, "content:write")
    return library.releases(library.known_repo(db, repo))


@router.post("/library/check", response_model=PreviewOut)
def check_release(body: CheckIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Download a release (or branch) of a source repo and show what it holds."""
    _need(user, "content:write")
    repo = library.known_repo(db, body.repo)
    data = library.download(body.ref, repo)
    return library.preview(db, data, "github", f"{repo}@{body.ref}")


@router.post("/library/check-latest", response_model=LatestOut)
def check_latest(db: Session = Depends(get_db), user=Depends(get_current_user)):
    """The newest release of every source repo at once, so the page can show
    what is new and which loaded packs have updates."""
    _need(user, "content:write")
    return library.check_latest(db)


@router.post("/library/upload", response_model=PreviewOut)
async def check_upload(file: UploadFile = File(...), db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Offline: the same preview, from a release zip carried over."""
    _need(user, "content:write")
    data = await file.read(MAX_ARCHIVE_BYTES + 1)
    if len(data) > MAX_ARCHIVE_BYTES:
        raise HTTPException(status_code=413, detail="That zip is too big.")
    name = (file.filename or "upload.zip").rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    return library.preview(db, data, "upload", name)


@router.post("/library/load", response_model=list[LibraryPackOut])
def load_packs(body: LoadIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _need(user, "content:write")
    loaded = library.load(db, body.token, body.keys, body.source, body.source_ref, user.id)
    return [
        LibraryPackOut(
            id=p.id, key=p.pack_key, type=p.type, title=p.title, summary=p.summary, version=p.version,
            level=p.level, minutes=p.minutes, items=p.item_count, frameworks=p.frameworks or [],
            tags=p.tags or [], active=p.active, source=p.source, source_ref=p.source_ref,
            loaded_at=p.loaded_at, loaded_by=getattr(user, "username", None), students=0, attempts=0,
            **_credits(p),
        )
        for p in loaded
    ]


@router.put("/library/{pack_id}", response_model=LibraryPackOut)
def set_active(pack_id: UUID, body: PackActiveIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Hide a pack from students (progress is kept) or show it again."""
    _need(user, "content:write")
    pack = db.get(ContentPack, pack_id)
    if pack is None:
        raise HTTPException(status_code=404, detail="No such pack")
    pack.active = body.active
    db.commit()
    db.refresh(pack)
    return LibraryPackOut(
        id=pack.id, key=pack.pack_key, type=pack.type, title=pack.title, summary=pack.summary,
        version=pack.version, level=pack.level, minutes=pack.minutes, items=pack.item_count,
        frameworks=pack.frameworks or [], tags=pack.tags or [], active=pack.active, source=pack.source,
        source_ref=pack.source_ref, loaded_at=pack.loaded_at, loaded_by=None,
        students=db.query(func.count(func.distinct(LearnAttempt.user_id)))
        .filter(LearnAttempt.content_pack_id == pack.id).scalar() or 0,
        attempts=db.query(LearnAttempt).filter(LearnAttempt.content_pack_id == pack.id).count(),
        **_credits(pack),
    )


# ------------------------------------------------------------ students

@router.get("/packs", response_model=list[LearnPackOut])
def list_packs(db: Session = Depends(get_db), user=Depends(get_current_user)):
    packs = (db.query(ContentPack).filter(ContentPack.active.is_(True), ContentPack.type != NOT_LEARN)
             .order_by(ContentPack.title.asc()).all())
    attempts = (
        db.query(LearnAttempt)
        .filter(LearnAttempt.user_id == user.id)
        .order_by(LearnAttempt.started_at.desc())
        .all()
    )
    by_pack: dict[UUID, list[LearnAttempt]] = {}
    for a in attempts:
        by_pack.setdefault(a.content_pack_id, []).append(a)
    return [_pack_out(p, _my_stats(by_pack.get(p.id, []))) for p in packs]


@router.get("/packs/{pack_id}", response_model=LearnPackDetailOut)
def get_pack(pack_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    pack = _pack_or_404(db, pack_id, user, include_hidden=True)
    attempts = (
        db.query(LearnAttempt)
        .filter(LearnAttempt.user_id == user.id, LearnAttempt.content_pack_id == pack.id)
        .order_by(LearnAttempt.started_at.desc())
        .all()
    )
    base = _pack_out(pack, _my_stats(attempts))
    cards = [CardOut(**c) for c in pack.items or []] if pack.type == "flashcards" else []
    return LearnPackDetailOut(**base.model_dump(), cards=cards, changes=pack.changes or [])


# Pack types whose tries are made from a secret random seed.
SEEDED_TYPES = {"pcap", "packets", "netmap"}


def _generator_tag(pack: ContentPack) -> str:
    """Which engine version makes this pack's tries ("arp@1", "packets@1")."""
    if pack.type == "packets":
        return PACKETS_TAG
    if pack.type == "netmap":
        return NETMAP_TAG
    try:
        return scenario_for(pack.settings or {}).tag
    except ScenarioError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.post("/packs/{pack_id}/attempts", response_model=AttemptOut, status_code=201)
def start_attempt(pack_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """A new try. Any open try of this pack stays as it was (not done)."""
    pack = _pack_or_404(db, pack_id, user, include_hidden=True)
    now = datetime.now(timezone.utc)
    attempt = LearnAttempt(content_pack_id=pack.id, user_id=user.id, pack_version=pack.version,
                           total=pack.item_count, answers={}, started_at=now, updated_at=now)
    if pack.type in SEEDED_TYPES:
        # New values every try: a fresh secret seed (see learn_pcap.py,
        # learn_netmap.py, learn_packets.py).
        attempt.seed = random_seed()
        attempt.generator = _generator_tag(pack)
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return _attempt_out(attempt)


@router.get("/attempts/{attempt_id}", response_model=AttemptOut)
def get_attempt(attempt_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    attempt = db.get(LearnAttempt, attempt_id)
    if attempt is None or attempt.user_id != user.id:
        raise HTTPException(status_code=404, detail="No such try")
    return _attempt_out(attempt)


@router.put("/attempts/{attempt_id}", response_model=AttemptOut)
def save_attempt(attempt_id: UUID, body: AttemptUpdateIn, db: Session = Depends(get_db),
                 user=Depends(get_current_user)):
    """Save answers so far ({card_id: "known" | "again"}). The server works
    out seen, known, score and done; done is every card answered."""
    attempt = db.get(LearnAttempt, attempt_id)
    if attempt is None or attempt.user_id != user.id:
        raise HTTPException(status_code=404, detail="No such try")
    if attempt.done:
        raise HTTPException(status_code=409, detail="This try is finished. Start a new one.")
    pack = db.get(ContentPack, attempt.content_pack_id)
    if pack.type != "flashcards":
        raise HTTPException(status_code=409, detail="Answer this activity's questions one at a time.")
    card_ids = [c["id"] for c in pack.items or []]
    if pack.version != attempt.pack_version:
        attempt.pack_version = pack.version
    merged = {**(attempt.answers or {}), **body.answers}
    result = score(merged, card_ids)
    attempt.answers = result["answers"]
    attempt.total = result["total"]
    attempt.seen = result["seen"]
    attempt.known = result["known"]
    attempt.score = result["score"]
    attempt.done = result["done"]
    now = datetime.now(timezone.utc)
    attempt.updated_at = now
    if attempt.done:
        attempt.finished_at = now
    db.commit()
    db.refresh(attempt)
    return _attempt_out(attempt)


# ------------------------------------------------------------ teachers

@router.get("/progress", response_model=ProgressOut)
def progress(class_id: UUID | None = None, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Every student (of a class, or of the school) against every active
    pack: tries, best and latest score, done."""
    _need(user, "teams:read")
    admin = is_platform_admin(user)
    if class_id:
        klass = db.get(SchoolClass, class_id)
        if klass is None or (not admin and klass.org_id != getattr(user, "org_id", None)):
            raise HTTPException(status_code=404, detail="Class not found")
        students = (
            db.query(User)
            .join(ClassMember, ClassMember.user_id == User.id)
            .filter(ClassMember.class_id == klass.id, ClassMember.role == "student")
            .order_by(User.username.asc())
            .all()
        )
    else:
        query = db.query(User).filter(User.role == RoleType.player)
        if not admin or getattr(user, "org_id", None):
            query = query.filter(User.org_id == getattr(user, "org_id", None))
        students = query.order_by(User.username.asc()).all()

    packs = (db.query(ContentPack).filter(ContentPack.active.is_(True), ContentPack.type != NOT_LEARN)
             .order_by(ContentPack.title.asc()).all())
    ids = [s.id for s in students]
    attempts = (
        db.query(LearnAttempt)
        .filter(LearnAttempt.user_id.in_(ids))
        .order_by(LearnAttempt.started_at.desc())
        .all()
        if ids else []
    )
    grid: dict[tuple, list[LearnAttempt]] = {}
    for a in attempts:
        grid.setdefault((a.user_id, a.content_pack_id), []).append(a)

    rows = []
    for s in students:
        cells = []
        for p in packs:
            mine = grid.get((s.id, p.id), [])
            stats = _my_stats(mine)
            cells.append(ProgressCellOut(
                pack_id=p.id, tries=stats.tries, started=bool(mine), best=stats.best, latest=stats.latest,
                done=stats.done,
                last_at=mine[0].updated_at if mine else None,
            ))
        rows.append(ProgressRowOut(user_id=s.id, username=s.username, avatar_url=s.avatar_url, cells=cells))
    return ProgressOut(
        packs=[ProgressPackOut(id=p.id, title=p.title, type=p.type, items=p.item_count) for p in packs],
        students=rows,
    )
