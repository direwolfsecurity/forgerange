# app/models/xapi_verb.py

from datetime import datetime
import uuid

from sqlalchemy import Text, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

class XapiVerb(Base):
    __tablename__ = "xapi_verbs"
    __table_args__ = {"schema": "public"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("public.xapi_profile.id", ondelete="CASCADE"),
    )

    iri: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    canonical_name: Mapped[str] = mapped_column(Text, nullable=False)

    profile = relationship(
        "XapiProfile", 
        back_populates="verbs",
        lazy="joined"
    )
