from fastapi import APIRouter, Depends
from app.models import User
from app.utils.security import get_current_user

router = APIRouter()

@router.get("/me")
def read_users_me(current_user: User = Depends(get_current_user)):
    return {
        "id": str(current_user.id),
        "handle": current_user.handle,
        "role": current_user.role.value,
        "created_at": current_user.created_at,
    }

