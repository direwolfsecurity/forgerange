# app/routes/auth.py

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.schemas.auth import LoginRequest, Token
from app.schemas.users import UserOut
from app.core.security import (
    verify_password,
    create_access_token,
    get_current_user,
)

router = APIRouter(
    prefix="/api",
      tags=["Auth"],
)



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
