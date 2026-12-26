from pydantic import BaseModel

class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"

class LoginRequest(BaseModel):
    username: str
    password: str
    # Only for people who turned on a phone code (2FA). Asked for with a 403.
    code: str = ""
