from pydantic import BaseModel, Field
from typing import List, Optional
from uuid import UUID


class FrameworkBindingIn(BaseModel):
    framework_id: UUID
    is_primary: bool = False
    notes: Optional[str] = None


class FrameworksFacetUpdate(BaseModel):
    frameworks: List[FrameworkBindingIn]
