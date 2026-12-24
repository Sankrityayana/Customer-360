import uuid

import pytest
from app.api.deps import CSRF_COOKIE, CSRF_HEADER
from app.core.security import hash_password
from app.core.settings import get_settings
from app.database.base import Base
from app.database.deps import get_session
from app.database.session import make_engine
from app.main import create_app
from app.models.audit_log import AuditLog
from app.models.case import Case
from app.models.customer import Customer
from app.models.role import Role
from app.models.user import User
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

PASSWORD = "correct-horse-battery"


@pytest.fixture
def engine(tmp_path):
    created = make_engine(f"sqlite:///{tmp_path / 'audit.db'}")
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


def make_case(session, customer_user, status="SUBMITTED", agent=None):
    profile = session.query(Customer).filter_by(user_id=customer_user.id).one()
    case = Case(
        case_reference=f"CASE-2026-{uuid.uuid4().hex[:5]}",
        customer_id=profile.id,
        case_type="SERVICE_REQUEST",
        category="OTHER",
        description="A description long enough to pass validation.",
        status=status,
        priority="NORMAL",
        assigned_agent_id=agent.id if agent else None,
    )
    session.add(case)
    session.commit()
    return case


@pytest.fixture
def people(session):
    return {
        "customer": make_user(session, "customer@example.com", "CUSTOMER"),
        "agent": make_user(session, "agent@example.com", "AGENT"),
        "admin": make_user(session, "admin@example.com", "ADMIN"),
    }


def test_signing_in_is_audited(client, session, people):
    sign_in(client, "customer@example.com")

    rows = session.query(AuditLog).filter_by(action="LOGIN").all()
    assert len(rows) == 1
    assert rows[0].actor_id == people["customer"].id
    assert rows[0].resource_type == "USER"


def test_a_failed_sign_in_is_not_audited(client, session, people):
    client.get("/api/v1/auth/csrf")
    client.post(
        "/api/v1/auth/login",
        json={"email": "customer@example.com", "password": "wrong-password"},
        headers=csrf(client),
    )

    assert session.query(AuditLog).filter_by(action="LOGIN").count() == 0


def test_creating_a_case_is_audited(client, session, people):
    sign_in(client, "customer@example.com")

    client.post(
        "/api/v1/cases",
        json={"case_type": "SERVICE_REQUEST", "category": "OTHER", "description": "x" * 30},
        headers=csrf(client),
    )

    row = session.query(AuditLog).filter_by(action="CASE_CREATED").one()
    assert row.resource_type == "CASE"
    assert row.actor_id == people["customer"].id


def test_a_status_change_is_audited_with_both_statuses(client, session, people):
    case = make_case(session, people["customer"], "ASSIGNED", agent=people["agent"])
    sign_in(client, "agent@example.com")

    client.patch(
        f"/api/v1/agent/cases/{case.id}/status",
        json={"status": "UNDER_REVIEW"},
        headers=csrf(client),
    )

    row = session.query(AuditLog).filter_by(action="CASE_STATUS_CHANGED").one()
    assert row.detail == "ASSIGNED -> UNDER_REVIEW"
    assert row.target_id == case.id


def test_an_internal_note_is_audited(client, session, people):
    case = make_case(session, people["customer"], "UNDER_REVIEW", agent=people["agent"])
    sign_in(client, "agent@example.com")

    client.post(
        f"/api/v1/agent/cases/{case.id}/messages",
        json={"body": "Internal only.", "is_internal": True},
        headers=csrf(client),
    )

    assert session.query(AuditLog).filter_by(action="INTERNAL_NOTE_ADDED").count() == 1


def test_a_visible_message_is_not_an_internal_note_event(client, session, people):
    case = make_case(session, people["customer"], "UNDER_REVIEW", agent=people["agent"])
    sign_in(client, "agent@example.com")

    client.post(
        f"/api/v1/agent/cases/{case.id}/messages",
        json={"body": "Visible to the customer.", "is_internal": False},
        headers=csrf(client),
    )

    assert session.query(AuditLog).filter_by(action="INTERNAL_NOTE_ADDED").count() == 0


def test_the_admin_audit_endpoint_returns_the_resource_type(client, session, people):
    case = make_case(session, people["customer"], "ASSIGNED", agent=people["agent"])
    sign_in(client, "agent@example.com")
    client.patch(
        f"/api/v1/agent/cases/{case.id}/status",
        json={"status": "UNDER_REVIEW"},
        headers=csrf(client),
    )
    sign_in(client, "admin@example.com")

    items = client.get("/api/v1/admin/audit").json()["data"]["items"]
    changed = next(row for row in items if row["action"] == "CASE_STATUS_CHANGED")

    assert changed["resource_type"] == "CASE"
