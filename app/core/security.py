from datetime import datetime, timedelta
from jose import jwt, JWTError
from passlib.context import CryptContext
from fastapi import HTTPException, status, Depends
from fastapi.security import HTTPBearer
from sqlalchemy.orm import Session
from app.models.base_models import RoleType
from cryptography.fernet import Fernet, InvalidToken

from app.db import get_db
from app.models.base_models import User
from app.config import settings

SECRET_KEY = "CHANGE_THIS_TO_A_LONG_RANDOM_SECRET"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

oauth2_scheme = HTTPBearer()


# ================================================================
#  JWT AUTHENTICATION
# ================================================================
def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)


def hash_password(password):
    return pwd_context.hash(password)


def create_access_token(data: dict, expires_delta: timedelta = None):
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta if expires_delta else timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


from fastapi import Request

def get_current_user(
    request: Request,
    db: Session = Depends(get_db)
):
    # 1. Try cookie first
    token = request.cookies.get("session")

    # 2. If no cookie, try Authorization: Bearer
    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.split(" ")[1]

    if not token:
        raise HTTPException(status_code=401, detail="Authentication required")

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Invalid token")
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

    from uuid import UUID
    user_uuid = UUID(user_id)

    user = db.query(User).filter(User.id == user_uuid).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")

    return user



def get_current_admin(user: User = Depends(get_current_user)):
    print("### LOADED SECURITY FILE:", __file__)

    if user.role is not RoleType.admin:
        raise HTTPException(status_code=403, detail="Admin privileges required")
    return user



# ================================================================
#  FERNET ENCRYPTION FOR PROXMOX PASSWORD STORAGE
# ================================================================

# Validate configuration first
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
