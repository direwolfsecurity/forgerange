# app/schemas/anchor_authoring.py

from uuid import UUID
from datetime import datetime
from typing import Any, List, Literal

from pydantic import BaseModel, Field

class AnchorRuleAuthoringOut(BaseModel):
    id: UUID
    match_verb_iri: str | None
    match_object_iri_prefix: str | None
    target_instance_id: UUID | None
    require_target_instance_id: bool
    created_at: datetime

    class Config:
        from_attributes = True

# -----------------------------------------
# Canonical Anchor Authoring Schemas (V2)
# -----------------------------------------

Visibility = Literal["listed", "hidden_until_earned", "hidden_until_debrief"]
ClaimType = Literal["observed", "flag", "answer"]


class AnchorAuthoringBase(BaseModel):
    experience_id: UUID
    key: str
    name: str
    description: str | None = None

    enabled: bool = True

    # Optional semantic bindings (authoring-time only)
    framework_id: UUID | None = None
    dimension_key: str | None = None

    # Opaque semantic payload — not interpreted in V2 MVP
    assertion_semantics: dict[str, Any] = Field(default_factory=dict)

    # Player-facing (PROVISIONAL; docs/anchor_play_slice_plan.md).
    prompt: str | None = None
    visibility: Visibility = "listed"
    reveal_reason: str | None = None
    claim_type: ClaimType = "observed"
    # answer: {"mode": "exact"|"regex", "accepted": [...], "normalize": [...]}
    claim_spec: dict[str, Any] = Field(default_factory=dict)


class AnchorAuthoringCreate(AnchorAuthoringBase):
    pass


class AnchorAuthoringUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    enabled: bool | None = None

    framework_id: UUID | None = None
    dimension_key: str | None = None

    assertion_semantics: dict[str, Any] | None = None

    prompt: str | None = None
    visibility: Visibility | None = None
    reveal_reason: str | None = None
    claim_type: ClaimType | None = None
    claim_spec: dict[str, Any] | None = None


class AnchorAuthoringOut(BaseModel):
    id: UUID
    experience_id: UUID
    key: str
    name: str
    description: str | None
    enabled: bool

    framework_id: UUID | None
    dimension_key: str | None
    assertion_semantics: dict[str, Any]

    prompt: str | None = None
    visibility: Visibility = "listed"
    reveal_reason: str | None = None
    claim_type: ClaimType = "observed"
    # The answer key. Only returned to callers who can write content; None
    # for read-only callers.
    claim_spec: dict[str, Any] | None = None

    # Lineage: the anchor this one was copied from, and its version number.
    source_anchor_id: UUID | None = None
    version: int = 1

    # True once any award exists. The anchor is then immutable; the UI offers
    # "copy to edit" from this flag rather than deciding anything itself.
    has_awards: bool = False

    created_at: datetime
    rules: List[AnchorRuleAuthoringOut] = Field(default_factory=list)

    class Config:
        from_attributes = True
