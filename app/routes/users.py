from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.db import get_db
from app.schemas.user import UserOut, UserCreate, UserUpdate
from app.crud import user as user_crud
from app.core.security import get_current_user, get_current_admin

router = APIRouter(tags=["Users"])

# -----------------------------
# ADMIN-ONLY: LIST ALL USERS
# -----------------------------
@router.get("/", response_model=list[UserOut], dependencies=[Depends(get_current_admin)])
def list_users(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    return user_crud.get_users(db, skip, limit)

# -----------------------------
# ADMIN: GET ANY USER
# USER: CAN ONLY VIEW THEMSELVES
# -----------------------------
@router.get("/{user_id}", response_model=UserOut)
def get_user(
    user_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    if str(current_user.id) != user_id and current_user.role.name != "admin":
        # Not admin and trying to read another user
        raise HTTPException(status_code=403, detail="Not authorized")
    return user_crud.get_user(db, user_id)

# -----------------------------
# ADMIN-ONLY: CREATE USER
# -----------------------------
@router.post("/", response_model=UserOut, status_code=201, dependencies=[Depends(get_current_admin)])
def create_user(data: UserCreate, db: Session = Depends(get_db)):
    return user_crud.create_user(db, data)

# -----------------------------
# ADMIN-ONLY: UPDATE USER
# -----------------------------
@router.put("/{user_id}", response_model=UserOut, dependencies=[Depends(get_current_admin)])
def update_user(user_id: str, data: UserUpdate, db: Session = Depends(get_db)):
    return user_crud.update_user(db, user_id, data)

# -----------------------------
# ADMIN-ONLY: DELETE USER
# -----------------------------
@router.delete("/{user_id}", dependencies=[Depends(get_current_admin)])
def delete_user(user_id: str, db: Session = Depends(get_db)):
    user_crud.delete_user(db, user_id)
    return {"detail": "Deleted"}
