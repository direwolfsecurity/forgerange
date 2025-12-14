# app/models/skill_node.py

import uuid
from typing import Optional, List

from sqlalchemy import Text, Enum, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

class SkillNode(Base):
    __tablename__ = "skill_nodes"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    kind: Mapped[str] = mapped_column(
        Enum("capability", "tactic", "technique", "subtechnique", name="skill_node_kind"),
        nullable=False,
    )

    code: Mapped[Optional[str]] = mapped_column(Text)  
    # e.g. T1595, T1595.002 (null for capability)

    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)

    parent_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.skill_nodes.id"),
    )

    parent: Mapped[Optional["SkillNode"]] = relationship(
        "SkillNode", remote_side="SkillNode.id"
    )
