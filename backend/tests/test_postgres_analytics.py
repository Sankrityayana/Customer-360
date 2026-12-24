"""Analytics against a real Postgres.

SQLite accepts comparisons Postgres rejects: `date(created_at) >= '2026-12-11'` passed every
test here and returned a 500 in production. These tests run the same queries on Postgres.

pgserver is imported directly, not with importorskip: it is a declared dev requirement, and a
silent skip would let these five tests disappear while the suite stayed green.
"""

import tempfile
from datetime import UTC, datetime, timedelta

import pgserver
import pytest
from app.core.security import hash_password  # noqa: E402
from app.database.base import Base  # noqa: E402
from app.models.case import Case  # noqa: E402
from app.models.case_history import CaseHistory  # noqa: E402
from app.models.customer import Customer  # noqa: E402
from app.models.role import Role  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services.analytics import summary  # noqa: E402
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session


@pytest.fixture(scope="module")
def pg_engine():
    server = pgserver.get_server(tempfile.mkdtemp())
    engine = create_engine(server.get_uri().replace("postgresql://", "postgresql+psycopg://"))
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def pg_session(pg_engine):
    with Session(pg_engine, expire_on_commit=False) as active:
        Base.metadata.drop_all(pg_engine)
        Base.metadata.create_all(pg_engine)
        for name in ("CUSTOMER", "AGENT", "SUPERVISOR", "ADMIN"):
            active.add(Role(name=name, description=name))
        active.commit()
        yield active


def seed(session):
    agent_role = session.query(Role).filter_by(name="AGENT").one()
    customer_role = session.query(Role).filter_by(name="CUSTOMER").one()
    agent = User(
        email="a@example.com",
        password_hash=hash_password("a-long-password-1"),
        role_id=agent_role.id,
    )
    person = User(
        email="c@example.com",
        password_hash=hash_password("a-long-password-1"),
        role_id=customer_role.id,
    )
    session.add_all([agent, person])
    session.commit()
    profile = Customer(user_id=person.id, full_name="Cust")
    session.add(profile)
    session.commit()

    now = datetime.now(UTC)
    rows = [("SUBMITTED", 10, None), ("RESOLVED", 30, 6), ("CLOSED", 40, 4)]
    for index, (status, created_hours, resolved_hours) in enumerate(rows):
        case = Case(
            case_reference=f"CASE-2026-{index:05d}",
            customer_id=profile.id,
            case_type="DISPUTE",
            category="OTHER",
            description="A description long enough to pass validation.",
            status=status,
            priority="NORMAL",
            assigned_agent_id=agent.id,
            created_at=now - timedelta(hours=created_hours),
            closed_at=(
                now - timedelta(hours=created_hours - resolved_hours - 1)
                if status == "CLOSED"
                else None
            ),
        )
        session.add(case)
        session.flush()
        if resolved_hours:
            session.add(
                CaseHistory(
                    case_id=case.id,
                    old_status="UNDER_REVIEW",
                    new_status="RESOLVED",
                    action="STATUS_CHANGED",
                    created_at=now - timedelta(hours=created_hours - resolved_hours),
                )
            )
    session.commit()


def test_the_summary_runs_on_postgres(pg_session):
    seed(pg_session)

    result = summary(pg_session)

    counts = {row["status"]: row["count"] for row in result["by_status"]}
    assert counts["SUBMITTED"] == 1
    assert counts["RESOLVED"] == 1
    assert counts["CLOSED"] == 1


def test_the_resolution_time_is_the_known_gap_on_postgres(pg_session):
    seed(pg_session)

    result = summary(pg_session)["resolution"]

    assert result["count"] == 2
    assert result["median_hours"] == 5.0
    assert result["p90_hours"] == 6.0


def test_the_volume_counts_are_not_zero_on_postgres(pg_session):
    seed(pg_session)

    volume = summary(pg_session)["volume"]

    assert sum(day["created"] for day in volume) == 3, "Postgres returns dates, not strings"
    assert sum(day["closed"] for day in volume) == 1


def test_the_agent_totals_match_on_postgres(pg_session):
    seed(pg_session)

    rows = summary(pg_session)["by_agent"]

    assert len(rows) == 1
    assert rows[0]["open"] == 1
    assert rows[0]["resolved"] == 2


def test_a_string_date_would_fail_on_postgres(pg_session):
    # The guard: this is the query that returned 500 in production.
    seed(pg_session)
    start = (datetime.now(UTC) - timedelta(days=13)).date()

    with pytest.raises(Exception) as caught:
        pg_session.execute(
            select(func.date(Case.created_at)).where(
                func.date(Case.created_at) >= start.isoformat()
            )
        ).all()
    pg_session.rollback()

    assert "does not exist" in str(caught.value).lower()
