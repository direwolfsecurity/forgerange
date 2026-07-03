# app/schemas/capabilities.py

from pydantic import BaseModel


class CapabilitiesOut(BaseModel):
    capabilities: list[str]
