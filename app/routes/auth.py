from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.db import get_db
from app.models.base_models import User
from app.schemas.auth import LoginRequest, Token
from app.core.security import verify_password, create_access_token
from app.schemas.user import UserOut
from app.core.security import get_current_user

router = APIRouter(tags=["Auth"])

@router.post("/login", response_model=Token)
def login(data: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == data.username).first()

    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid username or password")

    token = create_access_token({"sub": str(user.id)})

    return Token(access_token=token)



@router.get("/whoami", response_model=UserOut)
def whoami(current_user=Depends(get_current_user)):
    return current_user
