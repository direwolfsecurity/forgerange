# app/core/security.py

from datetime import datetime, timedelta
from uuid import UUID

from fastapi import HTTPException, Depends, Request
from fastapi.security import HTTPBearer
from jose import jwt, JWTError
from passlib.context import CryptContext
from sqlalchemy.orm import Session
from cryptography.fernet import InvalidToken

from app.core.fernet_keys import build_multifernet
from typing import Iterable, Callable, TypeVar, Optional
from fastapi import HTTPException, status
from sqlalchemy.orm import Query

from app.db import get_db
from app.models import User, RoleType
from app.config import settings


# ================================================================
#  CONFIG
# ================================================================

# JWT config is now sourced from config.py / environment
SECRET_KEY = settings.JWT_SECRET
ALGORITHM = settings.JWT_ALGORITHM

if not SECRET_KEY:
    raise RuntimeError(
        "JWT_SECRET is not set in the environment or .env file. "
        "Set JWT_SECRET before starting the ForgeRange backend."
    )

ACCESS_TOKEN_EXPIRE_MINUTES = 60

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = HTTPBearer()


# ================================================================
#  PASSWORD HASHING
# ================================================================
def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


# ================================================================
#  JWT ACCESS TOKENS
# ================================================================
def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + (
        expires_delta if expires_delta else timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


# ================================================================
#  CURRENT USER / ADMIN HELPERS
# ================================================================
def _extract_token_from_request(request: Request) -> str | None:
    """
    Consistently extract the JWT token from:
      1. HttpOnly 'session' cookie
      2. Authorization: Bearer <token>
    """
    # 1. Cookie
    token = request.cookies.get("session")
    if token:
        return token

    # 2. Authorization header
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        return auth_header.split(" ", 1)[1]

    return None


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
) -> User:
    token = _extract_token_from_request(request)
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
        user_uuid = UUID(user_id)
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid token format")

    user = db.query(User).filter(User.id == user_uuid).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")

    # A player who logged in with a setup code must pick a password first.
    # Until then, only these calls answer.
    if getattr(user, "must_change_password", False):
        if (request.method, request.url.path) not in FIRST_LOGIN_ALLOWED:
            raise HTTPException(
                status_code=403,
                detail="Choose your own password first (My account).",
            )

    return user


# The only calls a player may make before choosing their own password.
FIRST_LOGIN_ALLOWED = {
    ("GET", "/api/me"),
    ("GET", "/api/me/capabilities"),
    ("PUT", "/api/me/password"),
    ("DELETE", "/api/logout"),
}


def get_current_admin(user: User = Depends(get_current_user)) -> User:
    """
    Require that the current user has the admin role.
    """
    if user.role != RoleType.admin:
        raise HTTPException(status_code=403, detail="Admin privileges required")
    return user

T = TypeVar("T")

def require_roles(*allowed_roles: RoleType) -> Callable[[User], User]:
    """
    Dependency factory:
      current_user = Depends(require_roles(RoleType.admin, RoleType.instructor))

    super_admin is platform authority and passes every role gate.
    """
    def _dep(user: User = Depends(get_current_user)) -> User:
        if is_super_admin(user):
            return user
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient privileges",
            )
        return user
    return _dep


def is_super_admin(user: User) -> bool:
    """
    Platform-wide authority. Only super_admin is cross-org; `admin` is an
    ordinary org-scoped role. This is the single cross-org bypass predicate for
    the tenant helpers.
    """
    return getattr(user, "role", None) == RoleType.super_admin


def require_user_has_org(user: User) -> None:
    # super_admin is platform-level and may legitimately have no org; every
    # other role must be assigned to one.
    if getattr(user, "org_id", None) is None and not is_super_admin(user):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User is not assigned to an organization",
        )


def require_same_org(resource_org_id: UUID, user: User) -> None:
    """
    Enforce org boundary. Use 404 to avoid leaking existence across orgs.
    Only super_admin bypasses; org admins are confined to their own org.
    """
    if is_super_admin(user):
        return
    require_user_has_org(user)
    if resource_org_id != user.org_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")


def scoped_query(db: Session, model, user: User) -> Query:
    """
    Apply org scoping to collection queries where the model has org_id.
    super_admin gets full visibility. admin/instructor get org-only. Others denied.
    """
    if is_super_admin(user):
        return db.query(model)

    if user.role in (RoleType.admin, RoleType.instructor):
        require_user_has_org(user)
        return db.query(model).filter(model.org_id == user.org_id)

    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")


# ================================================================
#  FERNET ENCRYPTION FOR PROXMOX PASSWORD STORAGE
# ================================================================
# FORGERANGE_FERNET_KEY is one key, or several comma-separated, newest first:
# the first encrypts, all can decrypt (see app/core/fernet_keys.py and
# docs/fernet_rotation_runbook.md). A missing or malformed value stops the
# app at boot. The keys are read once at import, so a change needs a restart
# of every service that imports this module.
_fernet = build_multifernet(settings.FORGERANGE_FERNET_KEY)


def fernet_encrypt(plaintext: str) -> str:
    """
    Encrypt a UTF-8 string using Fernet symmetric encryption.
    Returns ciphertext as a UTF-8 string suitable for DB storage.
    """
    if plaintext is None:
        raise ValueError("Cannot encrypt None")
    token = _fernet.encrypt(plaintext.encode("utf-8"))
    return token.decode("utf-8")


def fernet_decrypt(token: str) -> str:
    """
    Decrypts a stored ciphertext from the database.
    Returns the original plaintext password.
    Raises HTTPException if the token cannot be decrypted.
    """
    try:
        plaintext = _fernet.decrypt(token.encode("utf-8"))
        return plaintext.decode("utf-8")
    except InvalidToken:
        raise HTTPException(
            status_code=500,
            detail="Unable to decrypt stored secret; check FORGERANGE_FERNET_KEY configuration.",
        )
