# app/models/skill_edge.py

from sqlalchemy import Enum, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base

class SkillEdge(Base):
    __tablename__ = "skill_edges"
    __table_args__ = {"schema": "forgerange"}

    from_skill_id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.skill_nodes.id"),
        primary_key=True,
    )

    to_skill_id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.skill_nodes.id"),
        primary_key=True,
    )

    edge_type: Mapped[str] = mapped_column(
        Enum("prerequisite", "related", "reinforces", name="skill_edge_type"),
        nullable=False,
    )
