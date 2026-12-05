# app/routes/practice.py
#
# Practice: hands-on VM labs (pack type "lab", migration 024). Labs are loaded
# through the Content library (app/routes/learn.py) from the labs repo.
#
# This first step only lists the labs and shows a lab's instructions at each
# Dreyfus level. Starting a lab (Proxmox), answering and scoring come next.
#
# Who may do what: anyone signed in sees the active labs and their
# instructions (like Learn). play:access is an event-scoped capability, so
# it is not used here: practice is outside events.

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db import get_db
from app.models.learn import ContentPack
from app.schemas.practice import LevelOut, PracticeLabDetailOut, PracticeLabOut
from app.services.practice.lab import LEVEL_NAMES, LEVELS, render_for_player

router = APIRouter(prefix="/api/practice", tags=["Practice"])

LAB = "lab"


def _lab_out(pack: ContentPack) -> PracticeLabOut:
    tasks = pack.items or []
    questions = [q for task in tasks for q in task.get("questions") or []]
    return PracticeLabOut(
        id=pack.id, key=pack.pack_key, title=pack.title, summary=pack.summary, version=pack.version,
        level=pack.level, minutes=pack.minutes, frameworks=pack.frameworks or [], tags=pack.tags or [],
        tasks=len(tasks), questions=len(questions), total_points=sum(q.get("points", 0) for q in questions),
        machines=len((pack.settings or {}).get("machines") or []),
        publisher=pack.publisher or "", authors=pack.authors or [], license=pack.license or "",
        released=pack.released, added_at=pack.created_at, updated_at=pack.loaded_at,
    )


@router.get("/labs", response_model=list[PracticeLabOut])
def list_labs(db: Session = Depends(get_db), user=Depends(get_current_user)):
    packs = (db.query(ContentPack).filter(ContentPack.type == LAB, ContentPack.active.is_(True))
             .order_by(ContentPack.title.asc()).all())
    return [_lab_out(p) for p in packs]


@router.get("/labs/{pack_id}", response_model=PracticeLabDetailOut)
def get_lab(pack_id: UUID, level: int = Query(1, ge=1, le=5),
            db: Session = Depends(get_db), user=Depends(get_current_user)):
    """A lab's instructions at one level (1 Novice ... 5 Expert), addresses filled in."""
    pack = db.get(ContentPack, pack_id)
    if pack is None or pack.type != LAB or not pack.active:
        raise HTTPException(status_code=404, detail="No such lab")
    settings = pack.settings or {}
    shown = render_for_player(settings, pack.items or [], level)
    hint_levels = set(settings.get("hint_levels") or [])
    has_hints = any(task.get("hint") for task in pack.items or [])
    return PracticeLabDetailOut(
        **_lab_out(pack).model_dump(),
        levels=[LevelOut(level=n, name=LEVEL_NAMES[n], hints=has_hints and n in hint_levels) for n in LEVELS],
        shown_level=level, level_name=shown["level_name"], objective=shown["objective"], intro=shown["intro"],
        lab_machines=shown["machines"], lab_tasks=shown["tasks"], changes=pack.changes or [],
    )
