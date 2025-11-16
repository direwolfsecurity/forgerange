from uuid import UUID
from datetime import datetime
from pydantic import BaseModel, EmailStr
from app.models.base_models import RoleType

class UserBase(BaseModel):
    username: str
    email: EmailStr | None = None
    role: RoleType = RoleType.player

class UserCreate(UserBase):
    password: str

class UserUpdate(BaseModel):
    username: str | None = None
    email: EmailStr | None = None
    role: RoleType | None = None

class UserOut(UserBase):
    id: UUID
    created_at: datetime
    updated_at: datetime
    team_id: UUID | None = None

    class Config:
        from_attributes = True
