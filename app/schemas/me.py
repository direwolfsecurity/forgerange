# app/schemas/me.py — a logged-in person's own account

from pydantic import BaseModel, ConfigDict, Field

MIN_PASSWORD = 10


class PasswordChangeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(max_length=200)
    new_password: str = Field(min_length=MIN_PASSWORD, max_length=200)
