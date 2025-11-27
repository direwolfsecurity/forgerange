# app/routes/auth.py
from fastapi import APIRouter, Depends, HTTPException, Response, Request
from sqlalchemy.orm import Session
from jose import jwt, JWTError
from uuid import UUID

from app.db import get_db
from app.models.base_models import User
from app.schemas.auth import LoginRequest, Token
from app.schemas.users import UserOut
from app.core.security import (
    verify_password,
    create_access_token,
    SECRET_KEY,
    ALGORITHM,
)

router = APIRouter(tags=["Auth"])


# ================================================================
# LOGIN — Sets HttpOnly "session" cookie + returns access token
# ================================================================
@router.post("/login", response_model=Token)
def login(
    data: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.username == data.username).first()

    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid username or password")

    token = create_access_token({"sub": str(user.id)})

    # DEV SETTINGS (HTTP):
    #  - secure=False so cookies work over http://
    #  - samesite="lax" is fine for form-based login + same-site navigation
    #
    # For production behind HTTPS:
    #  - secure=True
    #  - samesite="none"
    response.set_cookie(
        key="session",
        value=token,
        httponly=True,
        secure=False,        # True only behind HTTPS
        samesite="lax",
        max_age=60 * 60 * 24,
        path="/",
    )

    return Token(access_token=token)


# ================================================================
# TOKEN EXTRACTION (Cookie first, then Authorization header)
# ================================================================
def extract_token(request: Request):
    # Prefer HttpOnly cookie "session"
    cookie_token = request.cookies.get("session")
    if cookie_token:
        return cookie_token

    # Fall back to Authorization: Bearer <token>
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        return auth_header.split(" ")[1]

    return None


# ================================================================
# AUTHENTICATED USER RESOLUTION
# ================================================================
def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
):
    token = extract_token(request)
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required")

    # Decode JWT
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(status_code=401, detail="Invalid token")
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

    # Validate UUID
    try:
        uuid = UUID(user_id)
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid token format")

    # Query user
    user = db.query(User).filter(User.id == uuid).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")

    return user


# ================================================================
# WHOAMI — verify and return user identity/role
# ================================================================
@router.get("/me", response_model=UserOut)
def whoami(current_user: User = Depends(get_current_user)):
    """
    Return a fully serialized user that matches UserOut exactly.
    """
    return current_user


# ================================================================
# LOGOUT — Deletes session cookie
# ================================================================
@router.delete("/logout")
def logout_route(response: Response):
    response.delete_cookie(
        key="session",
        httponly=True,
        secure=False,   # Mirror login flags
        samesite="lax",
        path="/",
    )
    return {"status": "logged_out"}
