import uuid

from pydantic import BaseModel, Field


class CaseCreate(BaseModel):
    case_type: str = Field(pattern="^(DISPUTE|SERVICE_REQUEST)$")
    category: str = Field(min_length=3, max_length=40)
    # 20 characters stops "it broke" from becoming a case nobody can act on.
    description: str = Field(min_length=20, max_length=4000)
    transaction_id: uuid.UUID | None = None


class CaseOut(BaseModel):
    id: str
    case_reference: str
    case_type: str
    category: str
    status: str
    priority: str
    description: str
    transaction_id: str | None
    created_at: str


class CasePage(BaseModel):
    items: list[CaseOut]
    total: int
    limit: int
    offset: int


class HistoryOut(BaseModel):
    action: str
    old_status: str | None
    new_status: str | None
    created_at: str
