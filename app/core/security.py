# app/core/security.py

from datetime import datetime, timedelta
from uuid import UUID

from fastapi import HTTPException, Depends, Request
from fastapi.security import HTTPBearer
from jose import jwt, JWTError
from passlib.context import CryptContext
from sqlalchemy.orm import Session
from cryptography.fernet import Fernet, InvalidToken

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

    return user


def get_current_admin(user: User = Depends(get_current_user)) -> User:
    """
    Require that the current user has the admin role.
    """
    if user.role != RoleType.admin:
        raise HTTPException(status_code=403, detail="Admin privileges required")
    return user


# ================================================================
#  FERNET ENCRYPTION FOR PROXMOX PASSWORD STORAGE
# ================================================================
if not settings.FORGERANGE_FERNET_KEY:
    raise RuntimeError("FORGERANGE_FERNET_KEY is not set in .env or environment variables")

try:
    _fernet = Fernet(settings.FORGERANGE_FERNET_KEY.encode())
except Exception as e:
    raise RuntimeError(f"Invalid FORGERANGE_FERNET_KEY: {e}")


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
