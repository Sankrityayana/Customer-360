import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.case import Case
from app.models.customer import Customer
from app.models.notification import Notification
from app.models.user import User

# Which status changes the customer is told about, and how the message reads.
CUSTOMER_STATUS_TITLES = {
    "ASSIGNED": ("Your case was assigned", "An agent is now working on {reference}."),
    "UNDER_REVIEW": ("Your case is under review", "We are looking at {reference} now."),
    "AWAITING_CUSTOMER": (
        "We need more information",
        "We have asked for more detail on {reference}.",
    ),
    "ESCALATED": ("Your case was escalated", "{reference} has been escalated to a supervisor."),
    "RESOLVED": ("Your case was resolved", "{reference} has been resolved."),
    "REJECTED": ("Your case was rejected", "{reference} was rejected."),
    "CLOSED": ("Your case is closed", "{reference} is now closed."),
}


def notify(session: Session, user_id: uuid.UUID, title: str, message: str, case_id=None) -> None:
    # Added to the caller's session so the notification commits with the change that caused it.
    session.add(
        Notification(user_id=user_id, case_id=case_id, title=title, message=message, is_read=False)
    )


def _customer_user_id(session: Session, case: Case) -> uuid.UUID | None:
    return session.scalar(select(Customer.user_id).where(Customer.id == case.customer_id))


def case_submitted(session: Session, case: Case) -> None:
    customer = _customer_user_id(session, case)
    if customer:
        notify(
            session,
            customer,
            "Case submitted",
            f"We have received {case.case_reference}.",
            case.id,
        )


def case_assigned(session: Session, case: Case, agent_id: uuid.UUID) -> None:
    notify(
        session,
        agent_id,
        "Case assigned",
        f"{case.case_reference} is now yours.",
        case.id,
    )


def case_status_changed(session: Session, case: Case, previous: str, actor: User | None) -> None:
    customer = _customer_user_id(session, case)
    # The customer does not need telling about a change they just made themselves.
    if customer and (actor is None or actor.id != customer):
        title, body = CUSTOMER_STATUS_TITLES.get(
            case.status, ("Case updated", "{reference} has a new status.")
        )
        notify(session, customer, title, body.format(reference=case.case_reference), case.id)

    if case.assigned_agent_id and (actor is None or actor.id != case.assigned_agent_id):
        notify(
            session,
            case.assigned_agent_id,
            f"Case {case.status.lower()}",
            f"{case.case_reference} moved from {previous} to {case.status}.",
            case.id,
        )


def customer_message(session: Session, case: Case) -> None:
    # The customer wrote something; the agent working the case needs to know.
    if case.assigned_agent_id:
        notify(
            session,
            case.assigned_agent_id,
            "Customer replied",
            f"New message on {case.case_reference}.",
            case.id,
        )


def agent_message(session: Session, case: Case) -> None:
    # Only a customer-visible message reaches the customer.
    customer = _customer_user_id(session, case)
    if customer:
        notify(
            session,
            customer,
            "New message on your case",
            f"We replied on {case.case_reference}.",
            case.id,
        )


def for_user(
    session: Session, user: User, limit: int = 20, offset: int = 0
) -> tuple[list[Notification], int, int]:
    total = (
        session.scalar(
            select(func.count()).select_from(Notification).where(Notification.user_id == user.id)
        )
        or 0
    )
    unread = (
        session.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == user.id, Notification.is_read.is_(False))
        )
        or 0
    )
    rows = list(
        session.scalars(
            select(Notification)
            .where(Notification.user_id == user.id)
            .order_by(Notification.created_at.desc(), Notification.id)
            .limit(limit)
            .offset(offset)
        )
    )
    return rows, total, unread


def mark_read(session: Session, user: User, notification_id: uuid.UUID) -> Notification:
    from app.core.errors import ApiError

    row = session.get(Notification, notification_id)
    # Someone else's notification is a 404, not a 403: its existence is not their business.
    if row is None or row.user_id != user.id:
        raise ApiError(404, "NOT_FOUND", "no such notification")
    row.is_read = True
    session.commit()
    return row


def mark_all_read(session: Session, user: User) -> int:
    rows = list(
        session.scalars(
            select(Notification).where(
                Notification.user_id == user.id, Notification.is_read.is_(False)
            )
        )
    )
    for row in rows:
        row.is_read = True
    session.commit()
    return len(rows)
