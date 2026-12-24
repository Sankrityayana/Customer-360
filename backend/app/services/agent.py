import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models.case import Case
from app.models.case_message import CaseMessage
from app.models.user import User
from app.services import audit, notifications
from app.services.cases import TERMINAL, history_for, transition

SUPERVISOR_ROLES = {"SUPERVISOR", "ADMIN"}


def queue(session: Session, limit: int = 20, offset: int = 0):
    # Only cases nobody has claimed: an assigned case belongs to someone's own list.
    conditions = [Case.status == "SUBMITTED", Case.assigned_agent_id.is_(None)]
    total = session.scalar(select(func.count()).select_from(Case).where(*conditions)) or 0
    rows = list(
        session.scalars(
            select(Case)
            .where(*conditions)
            .order_by(Case.created_at, Case.id)
            .limit(limit)
            .offset(offset)
        )
    )
    return rows, total


def claim(session: Session, case_id: uuid.UUID, agent: User) -> Case:
    # Conditional update, not read-then-write: two agents opening the queue at the same time
    # both see an unclaimed case, and only one UPDATE can match.
    result = session.execute(
        update(Case)
        .where(Case.id == case_id, Case.assigned_agent_id.is_(None))
        .values(assigned_agent_id=agent.id, updated_at=datetime.now(UTC))
    )
    if result.rowcount == 0:
        existing = session.get(Case, case_id)
        if existing is None:
            raise ApiError(404, "NOT_FOUND", "case not found")
        raise ApiError(409, "ALREADY_CLAIMED", "another agent has already taken this case")

    session.commit()
    case = session.get(Case, case_id)
    transition(session, case, "ASSIGNED", agent, "CLAIMED")
    notifications.case_assigned(session, case, agent.id)
    session.commit()
    return case


def assigned_to(
    session: Session, agent: User, status: str | None = None, limit: int = 20, offset: int = 0
):
    conditions = [Case.assigned_agent_id == agent.id]
    if status:
        conditions.append(Case.status == status)
    total = session.scalar(select(func.count()).select_from(Case).where(*conditions)) or 0
    rows = list(
        session.scalars(
            select(Case)
            .where(*conditions)
            .order_by(Case.updated_at.desc(), Case.id)
            .limit(limit)
            .offset(offset)
        )
    )
    return rows, total


def case_for_agent(session: Session, case_id: uuid.UUID, agent: User) -> Case:
    case = session.get(Case, case_id)
    if case is None:
        raise ApiError(404, "NOT_FOUND", "case not found")
    # A supervisor may open any case; an agent only their own.
    if case.assigned_agent_id != agent.id and agent.role.name not in SUPERVISOR_ROLES:
        raise ApiError(403, "FORBIDDEN", "this case is not assigned to you")
    return case


def move(session: Session, case_id: uuid.UUID, target: str, agent: User) -> Case:
    case = case_for_agent(session, case_id, agent)
    transition(session, case, target, agent, f"STATUS_{target}")
    session.commit()
    return case


def add_message(
    session: Session,
    case_id: uuid.UUID,
    agent: User,
    body: str,
    is_internal: bool,
) -> CaseMessage:
    case = case_for_agent(session, case_id, agent)
    if case.status in TERMINAL:
        raise ApiError(409, "CASE_CLOSED", "a closed case cannot be changed")

    message = CaseMessage(
        case_id=case.id,
        author_id=agent.id,
        body=body,
        is_internal=is_internal,
        kind="NOTE" if is_internal else "MESSAGE",
    )
    session.add(message)
    # An internal note is for the team; only a visible message reaches the customer.
    if is_internal:
        audit.record(session, agent.id, "INTERNAL_NOTE_ADDED", case.id, "", "CASE")
    else:
        notifications.agent_message(session, case)
    session.commit()
    return message


def add_customer_message(session: Session, case: Case, customer: User, body: str) -> CaseMessage:
    if case.status in TERMINAL:
        raise ApiError(409, "CASE_CLOSED", "a closed case cannot be changed")
    message = CaseMessage(
        case_id=case.id,
        author_id=customer.id,
        body=body,
        is_internal=False,
        kind="MESSAGE",
    )
    session.add(message)
    notifications.customer_message(session, case)
    session.commit()
    return message


def messages_for_agent(session: Session, case_id: uuid.UUID) -> list[CaseMessage]:
    # The agent view is the only place internal notes are returned.
    return list(
        session.scalars(
            select(CaseMessage)
            .where(CaseMessage.case_id == case_id)
            .order_by(CaseMessage.created_at, CaseMessage.id)
        )
    )


def visible_messages_for_customer(session: Session, case_id: uuid.UUID) -> list[CaseMessage]:
    # The customer view filters at the query, not after the fetch, so a bug elsewhere cannot
    # hand back an internal note that was already loaded.
    return list(
        session.scalars(
            select(CaseMessage)
            .where(CaseMessage.case_id == case_id, CaseMessage.is_internal.is_(False))
            .order_by(CaseMessage.created_at, CaseMessage.id)
        )
    )


def detail_for_agent(session: Session, case_id: uuid.UUID, agent: User) -> dict:
    case = case_for_agent(session, case_id, agent)
    return {
        "case": case,
        "history": history_for(session, case.id),
        "messages": messages_for_agent(session, case.id),
    }
