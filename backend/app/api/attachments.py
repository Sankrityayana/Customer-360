import uuid

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import csrf_protect, current_user
from app.core.envelope import success
from app.core.errors import ApiError
from app.database.deps import get_session
from app.models.case import Case
from app.models.user import User
from app.services import attachments as service
from app.services import cases as case_service
from app.services import customers as customer_service

router = APIRouter(tags=["attachments"])


def _out(row) -> dict:
    return {
        "id": str(row.id),
        "filename": row.original_filename,
        "content_type": row.content_type,
        "size_bytes": row.size_bytes,
        "created_at": row.created_at.isoformat(),
    }


def _case_for(session: Session, user: User, case_id: uuid.UUID) -> Case:
    # The customer reaches only their own cases; staff reach the cases they may work.
    if user.role.name == "CUSTOMER":
        customer_id = customer_service.customer_id_for(session, user)
        return case_service.get_for_customer(session, customer_id, case_id)
    case = session.get(Case, case_id)
    if case is None:
        raise ApiError(404, "NOT_FOUND", "case not found")
    if user.role.name == "AGENT" and case.assigned_agent_id != user.id:
        raise ApiError(403, "FORBIDDEN", "this case is not assigned to you")
    return case


@router.post("/cases/{case_id}/attachments", status_code=201, dependencies=[Depends(csrf_protect)])
def upload(
    case_id: uuid.UUID,
    file: UploadFile = File(...),
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    case = _case_for(session, user, case_id)
    # The parser knows the size before the body is read: refuse here rather than pull a large
    # upload into memory only to reject it.
    if file.size is not None and file.size > service.MAX_BYTES:
        raise ApiError(413, "FILE_TOO_LARGE", "the file is larger than 5 MB", "file")
    # A sync endpoint runs in FastAPI's threadpool, which is where blocking work belongs: the
    # storage write (or a network PUT to Supabase) would otherwise stall the whole event loop.
    data = file.file.read()
    row = service.upload(
        session, case, user, file.filename or "file", file.content_type or "", data
    )
    return success(_out(row), "Attachment uploaded")


@router.get("/cases/{case_id}/attachments")
def list_attachments(
    case_id: uuid.UUID,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    case = _case_for(session, user, case_id)
    return success([_out(row) for row in service.for_case(session, case)])


@router.get("/attachments/{attachment_id}/download")
def download(
    attachment_id: uuid.UUID,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    row = service.get(session, attachment_id)
    _case_for(session, user, row.case_id)
    data = service.read(row)
    return Response(
        content=data,
        media_type=row.content_type,
        headers={
            # Always an attachment, never inline: a stored file must not run in the app's origin.
            "Content-Disposition": f'attachment; filename="{row.original_filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )
