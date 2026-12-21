import uuid
from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models.transaction import TRANSACTION_STATUSES, Transaction

MAX_LIMIT = 100


def list_for_customer(
    session: Session,
    customer_id: uuid.UUID,
    status: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    search: str | None = None,
    limit: int = 20,
    offset: int = 0,
):
    if status is not None and status not in TRANSACTION_STATUSES:
        raise ApiError(
            422, "INVALID_STATUS", f"status must be one of {list(TRANSACTION_STATUSES)}", "status"
        )
    if date_from and date_to and date_from > date_to:
        raise ApiError(422, "INVALID_RANGE", "date_from must not be after date_to", "date_from")
    if limit < 1 or limit > MAX_LIMIT:
        raise ApiError(422, "INVALID_LIMIT", f"limit must be between 1 and {MAX_LIMIT}", "limit")

    conditions = [Transaction.customer_id == customer_id]
    if status:
        conditions.append(Transaction.status == status)
    if date_from:
        conditions.append(Transaction.transaction_date >= date_from)
    if date_to:
        conditions.append(Transaction.transaction_date <= date_to)
    if search:
        pattern = f"%{search.lower()}%"
        conditions.append(
            or_(
                func.lower(Transaction.merchant_name).like(pattern),
                func.lower(Transaction.transaction_reference).like(pattern),
            )
        )

    total = session.scalar(select(func.count()).select_from(Transaction).where(*conditions)) or 0
    # Ordered by date then id: two rows on the same date would otherwise swap between pages.
    rows = list(
        session.scalars(
            select(Transaction)
            .where(*conditions)
            .order_by(Transaction.transaction_date.desc(), Transaction.id)
            .limit(limit)
            .offset(offset)
        )
    )
    return rows, total


def get_for_customer(session: Session, customer_id: uuid.UUID, transaction_id: uuid.UUID):
    row = session.get(Transaction, transaction_id)
    # 404 rather than 403: telling a caller that someone else's row exists is itself a leak.
    if row is None or row.customer_id != customer_id:
        raise ApiError(404, "NOT_FOUND", "transaction not found")
    return row
