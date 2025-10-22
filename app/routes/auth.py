from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel, constr
from app.db import get_db
from app.models import User, RoleType
from app.utils.security import hash_password, verify_password, create_access_token

router = APIRouter()

# ---------- Request Models ----------
class RegisterRequest(BaseModel):
    handle: constr(min_length=3, max_length=32)
    password: constr(min_length=6, max_length=72)

class LoginRequest(BaseModel):
    handle: constr(min_length=3, max_length=32)
    password: constr(min_length=6, max_length=72)

# ---------- Routes ----------
@router.post("/register", status_code=201)
def register_user(data: RegisterRequest, db: Session = Depends(get_db)):
    handle = data.handle.strip()
    password = data.password

    existing = db.query(User).filter(User.handle == handle).first()
    if existing:
        raise HTTPException(status_code=400, detail="Handle already exists")

    hashed_pw = hash_password(password[:72])
    user = User(handle=handle, password_hash=hashed_pw, role=RoleType.player)
    db.add(user)
    db.commit()
    db.refresh(user)

    return {"id": str(user.id), "handle": user.handle}


@router.post("/login")
def login_user(data: LoginRequest, db: Session = Depends(get_db)):
    handle = data.handle.strip()
    password = data.password

    user = db.query(User).filter(User.handle == handle).first()
    if not user or not verify_password(password[:72], user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    token = create_access_token({"sub": str(user.id)})
    return {"access_token": token, "token_type": "bearer"}

