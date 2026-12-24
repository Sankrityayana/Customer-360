from pydantic import BaseModel, Field


class RoleIn(BaseModel):
    role: str = Field(min_length=3, max_length=20)


class ActiveIn(BaseModel):
    is_active: bool


class AdminUserOut(BaseModel):
    id: str
    email: str
    role: str
    is_active: bool
    created_at: str


class AdminUserPage(BaseModel):
    items: list[AdminUserOut]
    total: int
    limit: int
    offset: int


class AuditOut(BaseModel):
    id: str
    actor_id: str | None
    action: str
    resource_type: str
    target_id: str | None
    detail: str
    created_at: str


class AuditPage(BaseModel):
    items: list[AuditOut]
    total: int
    limit: int
    offset: int
