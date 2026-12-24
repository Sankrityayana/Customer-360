import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models.case import Case
from app.models.case_history import CaseHistory
from app.models.role import Role
from app.models.user import User
from app.services import audit, notifications
from app.services.cases import TERMINAL, transition

ASSIGNABLE_ROLES = {"AGENT", "SUPERVISOR"}


def team_cases(
    session: Session,
    status: str | None = None,
    unassigned: bool = False,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[Case], int]:
    conditions = []
    if status:
        conditions.append(Case.status == status)
    if unassigned:
        conditions.append(Case.assigned_agent_id.is_(None))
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


def assignee_emails(session: Session, cases: list[Case]) -> dict:
    # The page needs the name of whoever holds a case even when they are no longer assignable
    # (role changed or deactivated), or it shows the case as unassigned.
    ids = {case.assigned_agent_id for case in cases if case.assigned_agent_id}
    if not ids:
        return {}
    return dict(session.execute(select(User.id, User.email).where(User.id.in_(ids))).all())


def assignable_agents(session: Session) -> list[User]:
    return list(
        session.scalars(
            select(User)
            .join(Role)
            .where(Role.name.in_(ASSIGNABLE_ROLES), User.is_active.is_(True))
            .order_by(User.email)
        )
    )


def assign(session: Session, actor: User, case_id: uuid.UUID, agent_id: uuid.UUID) -> Case:
    case = _case(session, case_id)
    if case.status in TERMINAL:
        # The spec is explicit: a closed case cannot be assigned again without a reopening.
        raise ApiError(409, "CASE_CLOSED", "a closed case cannot be assigned")

    agent = session.get(User, agent_id)
    if agent is None or not agent.is_active or agent.role.name not in ASSIGNABLE_ROLES:
        raise ApiError(
            422, "INVALID_ASSIGNEE", "assign to an active agent or supervisor", "agent_id"
        )

    previous = session.get(User, case.assigned_agent_id) if case.assigned_agent_id else None
    if previous is not None and previous.id == agent.id:
        raise ApiError(409, "NO_CHANGE", f"{agent.email} already has this case")

    case.assigned_agent_id = agent.id
    if case.status == "SUBMITTED":
        transition(session, case, "ASSIGNED", actor, "ASSIGNED")
    else:
        # Reassignment keeps the status and records who moved it.
        session.add(
            CaseHistory(
                case_id=case.id,
                actor_id=actor.id,
                old_status=case.status,
                new_status=case.status,
                action="REASSIGNED" if previous else "ASSIGNED",
            )
        )
    if case.status != "ASSIGNED" or previous is not None:
        # A SUBMITTED case moving to ASSIGNED already notified the agent through the status
        # change; a reassignment keeps the status and needs its own notification.
        notifications.case_assigned(session, case, agent.id)
    audit.record(
        session,
        actor.id,
        "CASE_REASSIGNED" if previous else "CASE_ASSIGNED",
        case.id,
        f"{previous.email if previous else 'unassigned'} -> {agent.email}",
        "CASE",
    )
    session.commit()
    return case


def escalate(session: Session, actor: User, case_id: uuid.UUID, reason: str = "") -> Case:
    case = _case(session, case_id)
    if case.status == "ESCALATED":
        raise ApiError(409, "NO_CHANGE", "this case is already escalated")
    transition(session, case, "ESCALATED", actor, "ESCALATED")
    audit.record(session, actor.id, "CASE_ESCALATED", case.id, reason[:200], "CASE")
    session.commit()
    return case


def decide_resolution(session: Session, actor: User, case_id: uuid.UUID, approve: bool) -> Case:
    case = _case(session, case_id)
    if case.status != "RESOLVED":
        raise ApiError(409, "NOT_RESOLVED", "only a resolved case can be approved or rejected")
    if approve:
        transition(session, case, "CLOSED", actor, "RESOLUTION_APPROVED")
    else:
        transition(session, case, "UNDER_REVIEW", actor, "RESOLUTION_REJECTED")
    audit.record(
        session,
        actor.id,
        "RESOLUTION_APPROVED" if approve else "RESOLUTION_REJECTED",
        case.id,
        "",
        "CASE",
    )
    session.commit()
    return case


def _case(session: Session, case_id: uuid.UUID) -> Case:
    case = session.get(Case, case_id)
    if case is None:
        raise ApiError(404, "NOT_FOUND", "case not found")
    return case
