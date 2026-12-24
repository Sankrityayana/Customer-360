import re
import uuid
from pathlib import PurePosixPath

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.storage import get_storage
from app.models.case import Case
from app.models.case_attachment import CaseAttachment
from app.models.user import User
from app.services.cases import TERMINAL

# Anything outside this set is replaced: a quote would break the Content-Disposition header,
# and a control character would be worse.
SAFE_FILENAME = re.compile(r"[^A-Za-z0-9._ -]")

# A short allow-list: the spec asks for type and size limits, and nothing here scans content.
ALLOWED_TYPES = {
    "application/pdf": ".pdf",
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "text/plain": ".txt",
    "text/csv": ".csv",
}
MAX_BYTES = 5 * 1024 * 1024


def upload(
    session: Session,
    case: Case,
    user: User,
    filename: str,
    content_type: str,
    data: bytes,
) -> CaseAttachment:
    if case.status in TERMINAL:
        raise ApiError(409, "CASE_CLOSED", "a closed case cannot be changed")
    if content_type not in ALLOWED_TYPES:
        raise ApiError(
            422,
            "UNSUPPORTED_TYPE",
            f"allowed types: {', '.join(sorted(ALLOWED_TYPES))}",
            "file",
        )
    if not data:
        raise ApiError(422, "EMPTY_FILE", "the file is empty", "file")
    if len(data) > MAX_BYTES:
        raise ApiError(413, "FILE_TOO_LARGE", "the file is larger than 5 MB", "file")

    # The name is kept for display only; the stored key is generated, so a name like
    # "../../etc/passwd" cannot reach the filesystem.
    safe_name = SAFE_FILENAME.sub("_", PurePosixPath(filename or "file").name)[:120].strip()
    safe_name = safe_name or "file"
    key = f"{case.id}/{uuid.uuid4().hex}{ALLOWED_TYPES[content_type]}"
    get_storage().save(key, data)

    row = CaseAttachment(
        case_id=case.id,
        uploaded_by=user.id,
        storage_key=key,
        original_filename=safe_name,
        content_type=content_type,
        size_bytes=len(data),
    )
    session.add(row)
    session.commit()
    return row


def for_case(session: Session, case: Case) -> list[CaseAttachment]:
    return list(
        session.scalars(
            select(CaseAttachment)
            .where(CaseAttachment.case_id == case.id)
            .order_by(CaseAttachment.created_at, CaseAttachment.id)
        )
    )


def get(session: Session, attachment_id: uuid.UUID) -> CaseAttachment:
    row = session.get(CaseAttachment, attachment_id)
    if row is None:
        raise ApiError(404, "NOT_FOUND", "no such attachment")
    return row


def read(row: CaseAttachment) -> bytes:
    return get_storage().read(row.storage_key)
