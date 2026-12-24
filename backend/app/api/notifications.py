import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import csrf_protect, current_user
from app.core.envelope import success
from app.database.deps import get_session
from app.models.user import User
from app.services import notifications as service

router = APIRouter(prefix="/notifications", tags=["notifications"])


def _out(row) -> dict:
    return {
        "id": str(row.id),
        "case_id": str(row.case_id) if row.case_id else None,
        "title": row.title,
        "message": row.message,
        "is_read": row.is_read,
        "created_at": row.created_at.isoformat(),
    }


@router.get("")
def list_notifications(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    rows, total, unread = service.for_user(session, user, limit, offset)
    return success(
        {
            "items": [_out(row) for row in rows],
            "total": total,
            "unread": unread,
            "limit": limit,
            "offset": offset,
        }
    )


@router.post("/{notification_id}/read", dependencies=[Depends(csrf_protect)])
def mark_read(
    notification_id: uuid.UUID,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    return success(_out(service.mark_read(session, user, notification_id)), "Marked as read")


@router.post("/read-all", dependencies=[Depends(csrf_protect)])
def mark_all_read(
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    count = service.mark_all_read(session, user)
    return success({"marked": count}, "All notifications marked as read")
