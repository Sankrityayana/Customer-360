from pydantic import BaseModel, Field


class MessageIn(BaseModel):
    body: str = Field(min_length=1, max_length=4000)
    # Defaults to internal: an agent note is not a customer email unless they say so.
    is_internal: bool = True


class StatusIn(BaseModel):
    status: str = Field(min_length=3, max_length=24)


class AgentCaseOut(BaseModel):
    id: str
    case_reference: str
    case_type: str
    category: str
    status: str
    priority: str
    assigned_to_me: bool
    created_at: str


class MessageOut(BaseModel):
    id: str
    body: str
    is_internal: bool
    kind: str
    created_at: str
