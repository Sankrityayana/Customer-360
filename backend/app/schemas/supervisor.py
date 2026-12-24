import uuid

from pydantic import BaseModel, Field


class AssignIn(BaseModel):
    agent_id: uuid.UUID


class EscalateIn(BaseModel):
    reason: str = Field(default="", max_length=200)


class ResolutionIn(BaseModel):
    approve: bool
