import uuid
from datetime import UTC, datetime, timedelta

import pytest
from app.api.deps import CSRF_COOKIE, CSRF_HEADER
from app.core.security import hash_password
from app.core.settings import get_settings
from app.database.base import Base
from app.database.deps import get_session
from app.database.session import make_engine
from app.main import create_app
from app.models.case import Case
from app.models.case_history import CaseHistory
from app.models.customer import Customer
from app.models.role import Role
from app.models.user import User
from app.services.analytics import summary
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

PASSWORD = "correct-horse-battery"


@pytest.fixture
def engine(tmp_path):
    created = make_engine(f"sqlite:///{tmp_path / 'an.db'}")
    Base.metadata.create_all(created)
    yield created
    created.dispose()


@pytest.fixture
def session(engine):
    with Session(engine, expire_on_commit=False) as active:
        for name in ("CUSTOMER", "AGENT", "SUPERVISOR", "ADMIN"):
            active.add(Role(name=name, description=name))
        active.commit()
        yield active


@pytest.fixture
def client(engine):
    app = create_app(get_settings())

    def session_override():
        with Session(engine, expire_on_commit=False) as active:
            yield active

    app.dependency_overrides[get_session] = session_override
    return TestClient(app)


def csrf(client):
    values = [cookie.value for cookie in client.cookies.jar if cookie.name == CSRF_COOKIE]
    if values:
        return {CSRF_HEADER: values[-1]}
    client.cookies.set(CSRF_COOKIE, "csrf-value")
    return {CSRF_HEADER: "csrf-value"}


def make_user(session, email, role_name):
    role = session.query(Role).filter_by(name=role_name).one()
    user = User(email=email, password_hash=hash_password(PASSWORD), role_id=role.id)
    session.add(user)
    session.flush()
    if role_name == "CUSTOMER":
        session.add(Customer(user_id=user.id, full_name=email.split("@")[0].title()))
    session.commit()
    return user


def sign_in(client, email):
    client.get("/api/v1/auth/csrf")
    client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD}, headers=csrf(client)
    )


def make_case(
    session, customer_user, status, agent=None, created=None, resolved_after=None, closed_at=None
):
    profile = session.query(Customer).filter_by(user_id=customer_user.id).one()
    case = Case(
        case_reference=f"CASE-2026-{uuid.uuid4().hex[:5]}",
        customer_id=profile.id,
        case_type="DISPUTE",
        category="OTHER",
        description="A description long enough to pass validation.",
        status=status,
        priority="NORMAL",
        assigned_agent_id=agent.id if agent else None,
        created_at=created or datetime.now(UTC),
        closed_at=closed_at,
    )
    session.add(case)
    session.flush()
    if resolved_after is not None:
        session.add(
            CaseHistory(
                case_id=case.id,
                actor_id=agent.id if agent else None,
                old_status="UNDER_REVIEW",
                new_status="RESOLVED",
                action="STATUS_CHANGED",
                created_at=(created or datetime.now(UTC)) + resolved_after,
            )
        )
    session.commit()
    return case


@pytest.fixture
def board(session):
    agent = make_user(session, "agent@example.com", "AGENT")
    other = make_user(session, "agent2@example.com", "AGENT")
    customer = make_user(session, "customer@example.com", "CUSTOMER")
    make_user(session, "supervisor@example.com", "SUPERVISOR")
    now = datetime.now(UTC)

    # One open, one resolved-and-closed, one resolved only, one assigned to the other agent.
    make_case(session, customer, "SUBMITTED", agent=agent, created=now - timedelta(hours=10))
    make_case(
        session,
        customer,
        "CLOSED",
        agent=agent,
        created=now - timedelta(hours=20),
        resolved_after=timedelta(hours=4),
    )
    make_case(
        session,
        customer,
        "RESOLVED",
        agent=agent,
        created=now - timedelta(hours=30),
        resolved_after=timedelta(hours=6),
    )
    make_case(session, customer, "UNDER_REVIEW", agent=other, created=now - timedelta(hours=2))
    return {"agent": agent, "other": other, "customer": customer}


def test_an_agent_cannot_read_the_board(client, board):
    sign_in(client, "agent@example.com")

    assert client.get("/api/v1/analytics/summary").status_code == 403


def test_a_supervisor_reads_the_board(client, board):
    sign_in(client, "supervisor@example.com")

    response = client.get("/api/v1/analytics/summary")

    assert response.status_code == 200
    assert response.json()["data"]["by_status"]


def test_the_status_counts_equal_the_cases_that_exist(client, board):
    sign_in(client, "supervisor@example.com")

    counts = {
        row["status"]: row["count"]
        for row in client.get("/api/v1/analytics/summary").json()["data"]["by_status"]
    }

    assert counts == {
        "SUBMITTED": 1,
        "ASSIGNED": 0,
        "UNDER_REVIEW": 1,
        "AWAITING_CUSTOMER": 0,
        "ESCALATED": 0,
        "RESOLVED": 1,
        "REJECTED": 0,
        "CLOSED": 1,
    }, "every status is listed, including the empty ones"


def test_the_agent_counts_match_the_board(client, board):
    sign_in(client, "supervisor@example.com")

    rows = {
        row["email"]: row
        for row in client.get("/api/v1/analytics/summary").json()["data"]["by_agent"]
    }

    # agent@example.com: one genuinely in flight (SUBMITTED); RESOLVED and CLOSED are finished
    # work, and both were resolved at some point.
    assert rows["agent@example.com"]["open"] == 1
    assert rows["agent@example.com"]["resolved"] == 2
    assert rows["agent2@example.com"]["open"] == 1
    assert rows["agent2@example.com"]["resolved"] == 0


def test_a_closed_case_still_counts_as_resolved_for_its_agent(client, board):
    sign_in(client, "supervisor@example.com")

    rows = {
        row["email"]: row
        for row in client.get("/api/v1/analytics/summary").json()["data"]["by_agent"]
    }

    # The CLOSED case was resolved before it was closed; closing is bookkeeping.
    assert rows["agent@example.com"]["resolved"] == 2


def test_resolution_time_is_the_known_gap(session, board):
    result = summary(session)["resolution"]

    # The two resolved cases took 4 and 6 hours, so the median is the mean of the two.
    assert result["count"] == 2
    assert result["median_hours"] == 5.0
    assert result["p90_hours"] == 6.0


def test_resolution_time_is_null_when_nothing_is_resolved(session):
    customer = make_user(session, "only@example.com", "CUSTOMER")
    make_case(session, customer, "SUBMITTED")

    result = summary(session)["resolution"]

    assert result == {"count": 0, "median_hours": None, "p90_hours": None}, (
        "zero would claim every case was resolved instantly"
    )


def test_the_volume_covers_fourteen_days_including_empty_ones(session, board):
    volume = summary(session)["volume"]

    assert len(volume) == 14
    assert volume[-1]["created"] >= 0
    assert all("date" in day and "created" in day and "closed" in day for day in volume)
    assert sum(day["created"] for day in volume) == 4


def test_a_resolved_case_is_not_counted_as_open_work(client, board):
    # It is done and waiting to be closed; counting it as open overstates the backlog.
    sign_in(client, "supervisor@example.com")

    rows = {
        row["email"]: row
        for row in client.get("/api/v1/analytics/summary").json()["data"]["by_agent"]
    }

    assert rows["agent@example.com"]["open"] == 1
    assert rows["agent@example.com"]["resolved"] == 2


def test_the_volume_counts_survive_a_date_typed_key():
    # Postgres returns datetime.date from date(); SQLite returns a string. Looking the day up
    # as a string must work for both, or the chart reads zero in production.
    from datetime import date

    from app.services.analytics import _by_day

    assert _by_day([(date(2026, 12, 20), 3)]) == {"2026-12-20": 3}
    assert _by_day([("2026-12-20", 3)]) == {"2026-12-20": 3}


def test_the_median_of_an_even_count_is_the_mean_of_the_middle_two():
    # Taking the lower of the two middle values would understate resolution time.
    from app.services.analytics import _median

    assert _median([1.0, 2.0, 3.0]) == 2.0
    assert _median([4.0, 6.0]) == 5.0
    assert _median([1.0, 2.0, 3.0, 4.0]) == 2.5
    assert _median([7.0]) == 7.0


def test_the_closed_series_counts_the_cases_closed_on_a_day(session, board):
    # Nothing asserted a value for "closed": the series could read zero for ever and stay green.
    customer = board["customer"]
    now = datetime.now(UTC)
    make_case(session, customer, "CLOSED", created=now - timedelta(hours=5), closed_at=now)

    volume = summary(session)["volume"]

    assert volume[-1]["closed"] == 1
    assert sum(day["closed"] for day in volume) == 1


def test_a_case_closed_before_the_window_is_not_counted(session, board):
    customer = board["customer"]
    old = datetime.now(UTC) - timedelta(days=30)
    make_case(session, customer, "CLOSED", created=old, closed_at=old)

    volume = summary(session)["volume"]

    assert sum(day["closed"] for day in volume) == 0


def test_the_seeded_demo_shows_a_real_resolution_time(session):
    # Created and resolved in the same instant made the dashboard report a median of 0.0 h,
    # which reads as a broken number in front of an audience.
    from scripts.seed_demo import build

    build(session, seed=3, customers=1, per_customer=2)

    resolution = summary(session)["resolution"]

    assert resolution["count"] >= 1
    assert resolution["median_hours"] > 0


def test_the_volume_queries_bind_a_date_not_a_string():
    # Postgres has no date >= text operator; the string comparison SQLite accepts raised
    # ProgrammingError in production, so the analytics page returned 500.
    from datetime import date

    from app.services.analytics import _closed_since, _created_since

    for statement in (_created_since(date(2026, 12, 11)), _closed_since(date(2026, 12, 11))):
        values = list(statement.compile().params.values())
        assert values, "the query has a bound parameter"
        assert all(isinstance(value, date) for value in values), values
