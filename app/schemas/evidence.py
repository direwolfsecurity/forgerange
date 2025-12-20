from datetime import datetime
from uuid import UUID
from pydantic import BaseModel


class EvidenceRecordOut(BaseModel):
    id: UUID

    participant_id: UUID
    experience_id: UUID
    target_instance_id: UUID | None
    experience_assignment_id: UUID | None

    lrs_statement_id: UUID
    verb_iri: str
    object_iri: str

    statement_timestamp: datetime
    lrs_stored_at: datetime
    received_at: datetime

    source: str
    created_at: datetime
