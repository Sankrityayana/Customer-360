from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.case import CASE_STATUSES, Case
from app.models.case_history import CaseHistory
from app.models.role import Role
from app.models.user import User

# A resolved case is no longer open work: it is done and waiting to be closed.
CLOSED_STATUSES = ("CLOSED", "RESOLVED", "REJECTED")
RESOLVED_STATUS = "RESOLVED"
VOLUME_DAYS = 14


def summary(session: Session, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    return {
        "by_status": _by_status(session),
        "by_agent": _by_agent(session),
        "resolution": _resolution(session),
        "volume": _volume(session, now),
    }


def _by_status(session: Session) -> list[dict]:
    counts = dict(session.execute(select(Case.status, func.count()).group_by(Case.status)).all())
    # Every status is listed, including the ones with no cases: a missing row reads as a bug.
    return [{"status": status, "count": counts.get(status, 0)} for status in CASE_STATUSES]


def _by_agent(session: Session) -> list[dict]:
    rows = session.execute(
        select(Case.assigned_agent_id, Case.status, func.count())
        .where(Case.assigned_agent_id.is_not(None))
        .group_by(Case.assigned_agent_id, Case.status)
    ).all()
    resolved_ids = set(
        session.scalars(
            select(CaseHistory.case_id).where(CaseHistory.new_status == RESOLVED_STATUS).distinct()
        )
    )

    agents: dict = {}
    for agent_id, status, count in rows:
        entry = agents.setdefault(agent_id, {"open": 0, "resolved": 0})
        if status not in CLOSED_STATUSES:
            entry["open"] += count

    for agent_id, case_id in session.execute(
        select(Case.assigned_agent_id, Case.id).where(Case.assigned_agent_id.is_not(None))
    ).all():
        if case_id in resolved_ids:
            agents[agent_id]["resolved"] += 1

    emails = dict(
        session.execute(
            select(User.id, User.email).join(Role).where(User.id.in_(agents.keys()))
        ).all()
    )
    return [
        {"agent_id": str(agent_id), "email": emails.get(agent_id, ""), **counts}
        for agent_id, counts in sorted(agents.items(), key=lambda item: emails.get(item[0], ""))
    ]


def _resolution(session: Session) -> dict:
    first_resolved = (
        select(CaseHistory.case_id, func.min(CaseHistory.created_at).label("resolved_at"))
        .where(CaseHistory.new_status == RESOLVED_STATUS)
        .group_by(CaseHistory.case_id)
        .subquery()
    )
    rows = session.execute(
        select(Case.created_at, first_resolved.c.resolved_at).join(
            first_resolved, first_resolved.c.case_id == Case.id
        )
    ).all()

    hours = sorted(
        (resolved_at - created_at).total_seconds() / 3600
        for created_at, resolved_at in rows
        if resolved_at is not None and created_at is not None
    )
    if not hours:
        # Null, not zero: zero would claim every case was resolved instantly.
        return {"count": 0, "median_hours": None, "p90_hours": None}
    return {
        "count": len(hours),
        "median_hours": _median(hours),
        "p90_hours": _percentile(hours, 0.9),
    }


def _median(ordered: list[float]) -> float:
    # The middle value, or the mean of the two middle ones: taking the lower of the two would
    # understate the time whenever the count is even.
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return round(ordered[middle], 2)
    return round((ordered[middle - 1] + ordered[middle]) / 2, 2)


def _percentile(ordered: list[float], fraction: float) -> float:
    index = min(len(ordered) - 1, int(round(fraction * (len(ordered) - 1))))
    return round(ordered[index], 2)


def _by_day(rows) -> dict[str, int]:
    return {str(day)[:10]: count for day, count in rows}


def _created_since(start: date):
    return (
        select(func.date(Case.created_at), func.count())
        .where(func.date(Case.created_at) >= start)
        .group_by(func.date(Case.created_at))
    )


def _closed_since(start: date):
    return (
        select(func.date(Case.closed_at), func.count())
        .where(Case.closed_at.is_not(None), func.date(Case.closed_at) >= start)
        .group_by(func.date(Case.closed_at))
    )


def _volume(session: Session, now: datetime) -> list[dict]:
    start = (now - timedelta(days=VOLUME_DAYS - 1)).date()
    # The bound value is a date, not an ISO string: Postgres has no date >= text operator, so
    # the string comparison that SQLite accepts raises ProgrammingError in production.
    # Postgres returns datetime.date and SQLite returns a string; the day is looked up as a
    # string, so the keys are normalised or every day would read zero in production.
    created = _by_day(session.execute(_created_since(start)).all())
    closed = _by_day(session.execute(_closed_since(start)).all())

    days = []
    for offset in range(VOLUME_DAYS):
        day = (start + timedelta(days=offset)).isoformat()
        days.append({"date": day, "created": created.get(day, 0), "closed": closed.get(day, 0)})
    return days
