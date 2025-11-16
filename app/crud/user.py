from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models.base_models import User
from app.schemas.user import UserCreate, UserUpdate
from app.core.security import hash_password

def get_user(db: Session, user_id: str):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user

def get_user_by_username(db: Session, username: str):
    return db.query(User).filter(User.username == username).first()

def get_users(db: Session, skip: int = 0, limit: int = 100):
    return db.query(User).offset(skip).limit(limit).all()

def create_user(db: Session, data: UserCreate):
    if get_user_by_username(db, data.username):
        raise HTTPException(status_code=400, detail="Username already exists")

    hashed_pw = hash_password(data.password)

    db_user = User(
        username=data.username,
        email=data.email,
        password_hash=hashed_pw,
        role=data.role,
    )

    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user

def update_user(db: Session, user_id: str, data: UserUpdate):
    user = get_user(db, user_id)

    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(user, field, value)

    db.commit()
    db.refresh(user)
    return user

def delete_user(db: Session, user_id: str):
    user = get_user(db, user_id)
    db.delete(user)
    db.commit()
    return True
