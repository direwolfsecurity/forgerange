from fastapi import APIRouter, Depends, HTTPException, Response, Request
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.base_models import User
from app.schemas.auth import LoginRequest, Token
from app.schemas.users import UserOut
from app.core.security import (
    verify_password,
    create_access_token
)
from jose import jwt, JWTError
from datetime import datetime
from uuid import UUID
from app.core.security import SECRET_KEY, ALGORITHM

router = APIRouter(tags=["Auth"])


# ================================================================
# LOGIN — sets HttpOnly cookie + returns access token
# ================================================================
@router.post("/login", response_model=Token)
def login(
    data: LoginRequest,
    response: Response,          # <-- MUST be here, no default
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(User.username == data.username).first()

    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid username or password")

    token = create_access_token({"sub": str(user.id)})

    # This WILL WORK now — response is real, not None
    response.set_cookie(
        key="session",
        value=token,
        httponly=True,
        secure=False,     # OK for HTTP (non-HTTPS dev)
        samesite="lax",   # correct for your setup
        max_age=60*60*24, 
        path="/",
    )

    return Token(access_token=token)

# ================================================================
# AUTH HELPERS — token from cookie OR Bearer
# ================================================================
def extract_token(request: Request):
    # Try cookie first
    cookie_token = request.cookies.get("session")
    if cookie_token:
        return cookie_token

    # Then Authorization header
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        return auth_header.split(" ")[1]

    return None


def get_current_user(
    request: Request,
    db: Session = Depends(get_db)
):
    token = extract_token(request)
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required")

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(status_code=401, detail="Invalid token")
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

    try:
        uuid = UUID(user_id)
    except ValueError:
        raise HTTPException(status_code=401, detail="Invalid token format")

    user = db.query(User).filter(User.id == uuid).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")

    return user


# ================================================================
# WHOAMI — verify and return user identity/role
# ================================================================
@router.get("/me", response_model=UserOut)
def whoami(current_user: User = Depends(get_current_user)):
    return current_user
