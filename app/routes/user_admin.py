from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.db import get_db
from app.models import User
from app.schemas.users import UserCreate, UserUpdate, UserOut
from passlib.context import CryptContext

router = APIRouter(
    prefix="/api/v1/entities/users",
    tags=["UsersAdmin"]
)

pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")


@router.get("/", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db)):
    return db.query(User).all()


@router.post("/", response_model=UserOut)
def create_user(data: UserCreate, db: Session = Depends(get_db)):
    hashed_pw = pwd.hash(data.password)

    user = User(
        username=data.username,
        email=data.email,
        password_hash=hashed_pw,
        role=data.role or "player",
        team_id=data.team_id,
    )

    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.put("/{user_id}", response_model=UserOut)
def update_user(user_id: str, data: UserUpdate, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(404, "User not found")

    for key, value in data.dict(exclude_unset=True).items():
        if key == "password" and value:
            setattr(user, "password_hash", pwd.hash(value))
        else:
            setattr(user, key, value)

    db.commit()
    db.refresh(user)
    return user


@router.delete("/{user_id}")
def delete_user(user_id: str, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(404, "User not found")

    db.delete(user)
    db.commit()
    return {"status": "deleted"}

