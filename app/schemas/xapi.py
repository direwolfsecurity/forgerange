from typing import Any, Dict, Optional
from uuid import UUID
from pydantic import BaseModel, Field, model_validator


class XAPIActorAccount(BaseModel):
    homePage: str
    name: str  # participant UUID as string


class XAPIActor(BaseModel):
    objectType: str = Field(default="Agent")
    account: XAPIActorAccount


class XAPIVerb(BaseModel):
    id: str  # IRI
    display: Optional[Dict[str, str]] = None


class XAPIObject(BaseModel):
    id: str  # IRI
    objectType: Optional[str] = "Activity"
    definition: Optional[Dict[str, Any]] = None


class XAPIContext(BaseModel):
    extensions: Optional[Dict[str, Any]] = None


class XAPIResult(BaseModel):
    response: Optional[str] = None
    duration: Optional[str] = None
    completion: Optional[bool] = None
    success: Optional[bool] = None


class XAPIStatementIn(BaseModel):
    actor: XAPIActor
    verb: XAPIVerb
    object: XAPIObject

    context: Optional[XAPIContext] = None
    result: Optional[XAPIResult] = None

    timestamp: Optional[str] = None

    @model_validator(mode="after")
    def validate_actor_uuid(self):
        """
        Enforce that actor.account.name is a valid UUID string.
        Do NOT resolve it here — only validate format.
        """
        try:
            UUID(self.actor.account.name)
        except Exception:
            raise ValueError("actor.account.name must be a valid UUID string")

        return self
