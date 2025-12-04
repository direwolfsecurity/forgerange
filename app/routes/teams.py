# app/routes/teams.py

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
    UploadFile,
    File
)
from sqlalchemy.orm import Session
from uuid import UUID
from pathlib import Path
import os
import io
from PIL import Image

from app.db import get_db
from app.core.security import get_current_admin
from app.models import Team, Organization
from app.schemas.teams import TeamCreate, TeamUpdate, TeamOut

router = APIRouter(
    prefix="/api/teams",
    tags=["Teams"],
)


# Directory used for team logo uploads
UPLOAD_DIR = Path("/opt/forgerange/uploads/team-logos")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


# ============================================================
# LIST TEAMS
# ============================================================
@router.get("", response_model=list[TeamOut])
def list_teams(
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return db.query(Team).order_by(Team.name.asc()).all()


# ============================================================
# CREATE TEAM  (org REQUIRED)
# ============================================================
@router.post("", response_model=TeamOut, status_code=status.HTTP_201_CREATED)
def create_team(
    data: TeamCreate,
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    # 1. Validate organization
    org = db.query(Organization).filter(Organization.id == data.org_id).first()
    if not org:
        raise HTTPException(status_code=400, detail="Organization not found")

    # 2. Duplicate name protection (global for now)
    if db.query(Team).filter(Team.name == data.name).first():
        raise HTTPException(status_code=400, detail="Team name already exists")

    team = Team(
        name=data.name,
        org_id=data.org_id,
        color=data.color,
    )

    db.add(team)
    db.commit()
    db.refresh(team)
    return team


# ============================================================
# GET TEAM BY ID
# ============================================================
@router.get("/{team_id}", response_model=TeamOut)
def get_team(
    team_id: UUID,
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")
    return team


# ============================================================
# UPDATE TEAM  (PARTIAL: name, org_id, color)
# ============================================================
@router.put("/{team_id}", response_model=TeamOut)
def update_team(
    team_id: UUID,
    data: TeamUpdate,
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")

    # ---- Update name ----
    if data.name is not None:
        team.name = data.name

    # ---- Update color ----
    if data.color is not None:
        team.color = data.color

    # ---- Update org ----
    if data.org_id is not None:
        org = db.query(Organization).filter(Organization.id == data.org_id).first()
        if not org:
            raise HTTPException(status_code=400, detail="Organization not found")
        team.org_id = data.org_id

    db.commit()
    db.refresh(team)
    return team


# ============================================================
# DELETE TEAM
# ============================================================
@router.delete("/{team_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_team(
    team_id: UUID,
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")

    db.delete(team)
    db.commit()
    return None


# ============================================================
# UPLOAD TEAM LOGO
# ============================================================
@router.post("/{team_id}/logo", summary="Upload Team Logo")
async def upload_team_logo(
    team_id: UUID,
    file: UploadFile = File(...),
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    # 1. Validate team exists
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")

    # 2. Validate file extension
    filename = os.path.basename(file.filename)
    ext = filename.split(".")[-1].lower()

    if ext not in {"png", "jpg", "jpeg", "gif"}:
        raise HTTPException(status_code=400, detail="Invalid file type")

    # 3. Read file bytes
    file_bytes = await file.read()

    try:
        # -------------------------------------------------------
        #    PROCESS IMAGE WITH PIL (AUTO-CROP + RESIZE)
        # -------------------------------------------------------
        img = Image.open(io.BytesIO(file_bytes))

        # Convert to RGB (important for PNG/JPEG compatibility)
        if img.mode not in ("RGB", "RGBA"):
            img = img.convert("RGB")

        # --- Center Crop to Square ---
        width, height = img.size
        min_dim = min(width, height)
        left = (width - min_dim) // 2
        top = (height - min_dim) // 2
        right = left + min_dim
        bottom = top + min_dim
        img = img.crop((left, top, right, bottom))

        # --- Resize to 256×256 ---
        img = img.resize((256, 256), Image.LANCZOS)

        # Prepare bytes for saving
        buffer = io.BytesIO()
        img.save(buffer, format="PNG", optimize=True)
        buffer.seek(0)

    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid image: {e}")

    # 4. Save to uploads directory
    UPLOAD_DIR = "/opt/forgerange/uploads/team-logos"
    os.makedirs(UPLOAD_DIR, exist_ok=True)

    safe_filename = f"{team_id}.png"  # overwrite old images cleanly
    filepath = os.path.join(UPLOAD_DIR, safe_filename)

    with open(filepath, "wb") as f:
        f.write(buffer.getvalue())

    # 5. Store the URL reference
    team.logo_url = f"/uploads/team-logos/{safe_filename}"
    db.commit()
    db.refresh(team)

    return {"status": "ok", "logo_url": team.logo_url}
