# app/routes/auth.py

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import User
from app.schemas.auth import LoginRequest, Token
from app.schemas.users import UserOut
from app.schemas.capabilities import CapabilitiesOut
from app.core.security import (
    create_access_token,
    get_current_user,
)
from app.core.capabilities import resolve_nav_capabilities
from app.services import login_guard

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
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.username == data.username).first()

    user = login_guard.check(db, request, username=data.username, user=user, password=data.password, code=data.code,
                             wrong=HTTPException(status_code=401, detail="Invalid username or password"))

    token = create_access_token({"sub": str(user.id)})

    # One site serves both the pages and /api (nginx in the classroom), so
    # SameSite=Lax is enough. Secure is on when FORGERANGE_COOKIE_SECURE=true
    # (the site is served over HTTPS); off, the cookie also works over http://.
    response.set_cookie(
        key="session",
        value=token,
        httponly=True,
        secure=settings.COOKIE_SECURE,  # FORGERANGE_COOKIE_SECURE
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
# MY CAPABILITIES — coarse, nav/affordance-gating capability set
# ================================================================
@router.get("/me/capabilities", response_model=CapabilitiesOut)
def my_capabilities(current_user: User = Depends(get_current_user)):
    """
    Self-scoped: a user reading their own resolved capabilities. Returns the
    role-granted, org-pruned-only set (see resolve_nav_capabilities) for
    coarse UI gating — not the fully scope-pruned set resolve_capabilities
    computes for a specific resource action.
    """
    caps = resolve_nav_capabilities(user=current_user, org_id=current_user.org_id)
    return CapabilitiesOut(capabilities=sorted(caps))


# ================================================================
# LOGOUT — Deletes session cookie
# ================================================================
@router.delete("/logout")
def logout_route(response: Response):
    response.delete_cookie(
        key="session",
        httponly=True,
        secure=settings.COOKIE_SECURE,  # mirror login flags
        samesite="lax",
        path="/",
    )
    return {"status": "logged_out"}
