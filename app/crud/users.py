from sqlalchemy.orm import Session
from uuid import UUID

from app.models.base_models import User
from app.schemas.users import UserCreate, UserUpdate
from app.core.security import hash_password


# -------------------------------------------
# LIST USERS
# -------------------------------------------
def get_users(db: Session):
    return db.query(User).order_by(User.created_at.desc()).all()


# -------------------------------------------
# GET USER BY ID
# -------------------------------------------
def get_user(db: Session, user_id: UUID):
    return db.query(User).filter(User.id == user_id).first()


# -------------------------------------------
# CREATE USER
# -------------------------------------------
def create_user(db: Session, data: UserCreate):
    if db.query(User).filter(User.username == data.username).first():
        raise ValueError("Username already exists")

    if data.email and db.query(User).filter(User.email == data.email).first():
        raise ValueError("Email already exists")

    new_user = User(
        username=data.username,
        email=data.email,
        role=data.role,
        password_hash=hash_password(data.password)
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user


# -------------------------------------------
# UPDATE USER
# -------------------------------------------
def update_user(db: Session, user_id: UUID, data: UserUpdate):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return None

    if data.username is not None:
        user.username = data.username

    if data.email is not None:
        user.email = data.email

    if data.role is not None:
        user.role = data.role

    if data.password is not None:
        user.password_hash = hash_password(data.password)

    db.commit()
    db.refresh(user)
    return user


# -------------------------------------------
# DELETE USER
# -------------------------------------------
def delete_user(db: Session, user_id: UUID):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return False

    db.delete(user)
    db.commit()
    return True
