import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import csrf_protect, require_roles
from app.core.envelope import success
from app.database.deps import get_session
from app.models.user import User
from app.schemas.admin import ActiveIn, AdminUserOut, AdminUserPage, AuditOut, AuditPage, RoleIn
from app.services import admin as service
from app.services import audit as audit_service

router = APIRouter(prefix="/admin", tags=["admin"])

ADMIN = require_roles("ADMIN")


def _user_out(user: User) -> dict:
    return AdminUserOut(
        id=str(user.id),
        email=user.email,
        role=user.role.name,
        is_active=user.is_active,
        created_at=user.created_at.isoformat(),
    ).model_dump()


@router.get("/users")
def list_users(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    search: str = Query("", max_length=80),
    _admin: User = Depends(ADMIN),
    session: Session = Depends(get_session),
):
    rows, total = service.list_users(session, limit, offset, search)
    page = AdminUserPage(
        items=[_user_out(user) for user in rows], total=total, limit=limit, offset=offset
    )
    return success(page.model_dump())


@router.patch("/users/{user_id}/role", dependencies=[Depends(csrf_protect)])
def change_role(
    user_id: uuid.UUID,
    payload: RoleIn,
    admin: User = Depends(ADMIN),
    session: Session = Depends(get_session),
):
    target = service.change_role(session, admin, user_id, payload.role)
    return success(_user_out(target), "Role changed")


@router.patch("/users/{user_id}/active", dependencies=[Depends(csrf_protect)])
def set_active(
    user_id: uuid.UUID,
    payload: ActiveIn,
    admin: User = Depends(ADMIN),
    session: Session = Depends(get_session),
):
    target = service.set_active(session, admin, user_id, payload.is_active)
    return success(_user_out(target), "Account updated")


@router.get("/audit")
def audit_log(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    _admin: User = Depends(ADMIN),
    session: Session = Depends(get_session),
):
    rows, total = audit_service.list_recent(session, limit, offset)
    page = AuditPage(
        items=[
            AuditOut(
                id=str(row.id),
                actor_id=str(row.actor_id) if row.actor_id else None,
                action=row.action,
                resource_type=row.resource_type,
                target_id=str(row.target_id) if row.target_id else None,
                detail=row.detail,
                created_at=row.created_at.isoformat(),
            ).model_dump()
            for row in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
    )
    return success(page.model_dump())
