from fastapi import APIRouter, Depends, HTTPException
from app.db import get_db
from app.models import User
from app.routes.auth import get_current_user

router = APIRouter()

@router.get("/me")
def auth_me(current_user: User = Depends(get_current_user)):
    """
    Returns the logged-in user's identity + role.
    """
    if not current_user:
        raise HTTPException(status_code=401, detail="Not authenticated")

    return {
        "user": {
            "id": str(current_user.id),
            "username": current_user.username,
            "role": current_user.role,     # IMPORTANT: must be admin/player
        }
    }
