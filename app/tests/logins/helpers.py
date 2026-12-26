from uuid import uuid4

from app.core.security import hash_password
from app.models import User

PASSWORD = "right-password-12"


def make_user(db, role):
    user = User(username=f"u{uuid4().hex[:8]}", password_hash=hash_password(PASSWORD), role=role,
                platform_roles=[role.value])
    db.add(user)
    db.flush()
    return user


def log_in(client, user, password=PASSWORD, **extra):
    return client.post("/api/login", json={"username": user.username, "password": password, **extra})
