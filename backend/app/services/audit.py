import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog


def record(
    session: Session,
    actor_id: uuid.UUID | None,
    action: str,
    target_id: uuid.UUID | None = None,
    detail: str = "",
    resource_type: str = "",
) -> None:
    # Added to the same session as the change it describes, so the two commit together or not
    # at all: a log that can disagree with the users table is worse than no log.
    session.add(
        AuditLog(
            actor_id=actor_id,
            action=action,
            target_id=target_id,
            detail=detail,
            resource_type=resource_type,
        )
    )


def list_recent(session: Session, limit: int, offset: int) -> tuple[list[AuditLog], int]:
    total = session.scalar(select(func.count()).select_from(AuditLog)) or 0
    rows = list(
        session.scalars(
            select(AuditLog)
            .order_by(AuditLog.created_at.desc(), AuditLog.id)
            .limit(limit)
            .offset(offset)
        )
    )
    return rows, total
