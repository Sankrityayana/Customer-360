import hashlib
import json
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models.case import (
    CASE_STATUSES,
    DISPUTE_CATEGORIES,
    REQUEST_CATEGORIES,
    Case,
)
from app.models.case_history import CaseHistory
from app.models.idempotency import IdempotencyRecord
from app.models.transaction import Transaction
from app.models.user import User
from app.services import audit, notifications

# One dict, not a chain of ifs: the diagram and the code cannot drift apart.
ALLOWED_TRANSITIONS = {
    "SUBMITTED": {"ASSIGNED", "ESCALATED", "REJECTED", "CLOSED"},
    "ASSIGNED": {"UNDER_REVIEW", "AWAITING_CUSTOMER", "ESCALATED", "CLOSED"},
    "UNDER_REVIEW": {"AWAITING_CUSTOMER", "RESOLVED", "REJECTED", "ESCALATED"},
    "AWAITING_CUSTOMER": {"UNDER_REVIEW", "ESCALATED", "CLOSED"},
    "ESCALATED": {"UNDER_REVIEW", "RESOLVED", "REJECTED"},
    "RESOLVED": {"CLOSED", "UNDER_REVIEW"},
    "REJECTED": {"CLOSED"},
    "CLOSED": set(),
}

TERMINAL = {"CLOSED"}


def can_transition(current: str, target: str) -> bool:
    return target in ALLOWED_TRANSITIONS.get(current, set())


def transition(session: Session, case: Case, target: str, actor: User | None, action: str):
    if case.status in TERMINAL:
        raise ApiError(409, "CASE_CLOSED", "a closed case cannot be changed")
    if target not in CASE_STATUSES:
        raise ApiError(
            422, "INVALID_STATUS", f"status must be one of {list(CASE_STATUSES)}", "status"
        )
    if not can_transition(case.status, target):
        raise ApiError(
            409,
            "INVALID_TRANSITION",
            f"{case.status} cannot move to {target}",
            "status",
        )

    previous = case.status
    case.status = target
    if target in TERMINAL:
        case.closed_at = datetime.now(UTC)
    # Every transition writes a row: a status change with no history is a silent edit.
    session.add(
        CaseHistory(
            case_id=case.id,
            actor_id=actor.id if actor else None,
            old_status=previous,
            new_status=target,
            action=action,
        )
    )
    notifications.case_status_changed(session, case, previous, actor)
    audit.record(
        session,
        actor.id if actor else None,
        "CASE_STATUS_CHANGED",
        case.id,
        f"{previous} -> {target}",
        "CASE",
    )
    return case


def next_reference(session: Session) -> str:
    year = datetime.now(UTC).year
    prefix = f"CASE-{year}-"
    # The highest existing number, not the row count: a deleted case would otherwise make the
    # next reference collide with one that still exists. Fixed width, so max() sorts correctly.
    last = session.scalar(
        select(func.max(Case.case_reference)).where(Case.case_reference.like(f"{prefix}%"))
    )
    if last is None:
        return f"{prefix}00001"
    return f"{prefix}{int(last.rsplit('-', 1)[1]) + 1:05d}"


def _validate_category(case_type: str, category: str) -> None:
    allowed = DISPUTE_CATEGORIES if case_type == "DISPUTE" else REQUEST_CATEGORIES
    if category not in allowed:
        raise ApiError(
            422, "INVALID_CATEGORY", f"category must be one of {list(allowed)}", "category"
        )


def create(
    session: Session,
    user: User,
    customer_id: uuid.UUID,
    case_type: str,
    category: str,
    description: str,
    transaction_id: uuid.UUID | None = None,
) -> Case:
    if case_type not in ("DISPUTE", "SERVICE_REQUEST"):
        raise ApiError(422, "INVALID_TYPE", "case_type must be DISPUTE or SERVICE_REQUEST")
    _validate_category(case_type, category)

    if case_type == "DISPUTE":
        if transaction_id is None:
            raise ApiError(
                422, "TRANSACTION_REQUIRED", "a dispute needs a transaction", "transaction_id"
            )
        transaction = session.get(Transaction, transaction_id)
        # Same 404 as a missing row: another customer's transaction must not be distinguishable.
        if transaction is None or transaction.customer_id != customer_id:
            raise ApiError(404, "NOT_FOUND", "transaction not found", "transaction_id")
    else:
        transaction_id = None

    case = Case(
        case_reference=next_reference(session),
        customer_id=customer_id,
        transaction_id=transaction_id,
        case_type=case_type,
        category=category,
        description=description,
        status="SUBMITTED",
        priority="NORMAL",
    )
    session.add(case)
    session.flush()
    session.add(
        CaseHistory(
            case_id=case.id,
            actor_id=user.id,
            old_status=None,
            new_status="SUBMITTED",
            action="CREATED",
        )
    )
    notifications.case_submitted(session, case)
    audit.record(session, user.id, "CASE_CREATED", case.id, case.case_reference, "CASE")
    session.commit()
    return case


def list_for_customer(
    session: Session,
    customer_id: uuid.UUID,
    status: str | None = None,
    limit: int = 20,
    offset: int = 0,
):
    conditions = [Case.customer_id == customer_id]
    if status:
        conditions.append(Case.status == status)
    total = session.scalar(select(func.count()).select_from(Case).where(*conditions)) or 0
    rows = list(
        session.scalars(
            select(Case)
            .where(*conditions)
            .order_by(Case.created_at.desc(), Case.id)
            .limit(limit)
            .offset(offset)
        )
    )
    return rows, total


def get_for_customer(session: Session, customer_id: uuid.UUID, case_id: uuid.UUID) -> Case:
    case = session.get(Case, case_id)
    if case is None or case.customer_id != customer_id:
        raise ApiError(404, "NOT_FOUND", "case not found")
    return case


def history_for(session: Session, case_id: uuid.UUID) -> list[CaseHistory]:
    return list(
        session.scalars(
            select(CaseHistory)
            .where(CaseHistory.case_id == case_id)
            .order_by(CaseHistory.created_at, CaseHistory.id)
        )
    )


def replay(session: Session, user: User, key: str, request_body: dict):
    # Returns a stored response if this key was already used, so a retried POST does not
    # create a second case.
    digest = hashlib.sha256(json.dumps(request_body, sort_keys=True).encode()).hexdigest()
    stored = session.scalar(
        select(IdempotencyRecord).where(
            IdempotencyRecord.user_id == user.id, IdempotencyRecord.idempotency_key == key
        )
    )
    if stored is None:
        return None
    if stored.request_hash != digest:
        raise ApiError(
            409, "IDEMPOTENCY_CONFLICT", "this key was used with a different request body"
        )
    return stored.response_body


def remember(session: Session, user: User, key: str, request_body: dict, status: int, body: dict):
    digest = hashlib.sha256(json.dumps(request_body, sort_keys=True).encode()).hexdigest()
    session.add(
        IdempotencyRecord(
            user_id=user.id,
            idempotency_key=key,
            request_hash=digest,
            response_status=status,
            response_body=body,
        )
    )
    session.commit()
