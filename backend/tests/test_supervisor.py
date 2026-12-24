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
from app.models.case_history import CaseHistory
from app.models.customer import Customer
from app.models.role import Role
from app.models.user import User
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

PASSWORD = "correct-horse-battery"


@pytest.fixture
def engine(tmp_path):
    created = make_engine(f"sqlite:///{tmp_path / 'sup.db'}")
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


def make_user(session, email, role_name, active=True):
    role = session.query(Role).filter_by(name=role_name).one()
    user = User(
        email=email,
        password_hash=hash_password(PASSWORD),
        role_id=role.id,
        is_active=active,
    )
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
        case_type="DISPUTE",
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
def team(session):
    return {
        "supervisor": make_user(session, "supervisor@example.com", "SUPERVISOR"),
        "agent": make_user(session, "agent@example.com", "AGENT"),
        "agent2": make_user(session, "agent2@example.com", "AGENT"),
        "gone": make_user(session, "gone@example.com", "AGENT", active=False),
        "customer": make_user(session, "customer@example.com", "CUSTOMER"),
    }


def test_an_agent_cannot_reach_the_supervisor_routes(client, team):
    sign_in(client, "agent@example.com")

    assert client.get("/api/v1/supervisor/cases").status_code == 403
    assert client.get("/api/v1/supervisor/agents").status_code == 403


def test_a_supervisor_lists_every_case(client, session, team):
    make_case(session, team["customer"], "SUBMITTED")
    make_case(session, team["customer"], "RESOLVED", agent=team["agent"])
    sign_in(client, "supervisor@example.com")

    body = client.get("/api/v1/supervisor/cases").json()["data"]

    assert body["total"] == 2


def test_the_unassigned_filter(client, session, team):
    make_case(session, team["customer"], "SUBMITTED")
    make_case(session, team["customer"], "UNDER_REVIEW", agent=team["agent"])
    sign_in(client, "supervisor@example.com")

    body = client.get("/api/v1/supervisor/cases?unassigned=true").json()["data"]

    assert body["total"] == 1
    assert body["items"][0]["assigned_agent_id"] is None


def test_the_assign_list_holds_only_active_agents(client, team):
    sign_in(client, "supervisor@example.com")

    emails = [row["email"] for row in client.get("/api/v1/supervisor/agents").json()["data"]]

    assert "agent@example.com" in emails
    assert "gone@example.com" not in emails, "a deactivated agent cannot take work"
    assert "customer@example.com" not in emails


def test_assigning_moves_a_submitted_case_to_assigned(client, session, team):
    case = make_case(session, team["customer"], "SUBMITTED")
    sign_in(client, "supervisor@example.com")

    response = client.post(
        f"/api/v1/supervisor/cases/{case.id}/assign",
        json={"agent_id": str(team["agent"].id)},
        headers=csrf(client),
    )

    assert response.status_code == 200
    assert response.json()["data"]["status"] == "ASSIGNED"
    session.expire_all()
    stored = session.get(Case, case.id)
    assert stored.assigned_agent_id == team["agent"].id


def test_reassigning_keeps_the_status_and_is_audited(client, session, team):
    case = make_case(session, team["customer"], "UNDER_REVIEW", agent=team["agent"])
    sign_in(client, "supervisor@example.com")

    response = client.post(
        f"/api/v1/supervisor/cases/{case.id}/assign",
        json={"agent_id": str(team["agent2"].id)},
        headers=csrf(client),
    )

    assert response.status_code == 200
    assert response.json()["data"]["status"] == "UNDER_REVIEW"
    rows = session.query(AuditLog).filter_by(action="CASE_REASSIGNED").all()
    assert len(rows) == 1
    assert rows[0].detail == "agent@example.com -> agent2@example.com"


def test_a_closed_case_cannot_be_assigned(client, session, team):
    case = make_case(session, team["customer"], "CLOSED", agent=team["agent"])
    sign_in(client, "supervisor@example.com")

    response = client.post(
        f"/api/v1/supervisor/cases/{case.id}/assign",
        json={"agent_id": str(team["agent2"].id)},
        headers=csrf(client),
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CASE_CLOSED"


def test_a_deactivated_agent_cannot_be_assigned(client, session, team):
    case = make_case(session, team["customer"], "SUBMITTED")
    sign_in(client, "supervisor@example.com")

    response = client.post(
        f"/api/v1/supervisor/cases/{case.id}/assign",
        json={"agent_id": str(team["gone"].id)},
        headers=csrf(client),
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_ASSIGNEE"


def test_assigning_to_the_same_agent_is_refused(client, session, team):
    case = make_case(session, team["customer"], "UNDER_REVIEW", agent=team["agent"])
    sign_in(client, "supervisor@example.com")

    response = client.post(
        f"/api/v1/supervisor/cases/{case.id}/assign",
        json={"agent_id": str(team["agent"].id)},
        headers=csrf(client),
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "NO_CHANGE"


def test_escalating_moves_the_case_and_writes_history(client, session, team):
    case = make_case(session, team["customer"], "UNDER_REVIEW", agent=team["agent"])
    sign_in(client, "supervisor@example.com")

    response = client.post(
        f"/api/v1/supervisor/cases/{case.id}/escalate",
        json={"reason": "customer called twice"},
        headers=csrf(client),
    )

    assert response.status_code == 200
    assert response.json()["data"]["status"] == "ESCALATED"
    history = session.query(CaseHistory).filter_by(case_id=case.id, new_status="ESCALATED").all()
    assert len(history) == 1
    audit_row = session.query(AuditLog).filter_by(action="CASE_ESCALATED").one()
    assert audit_row.detail == "customer called twice"


def test_escalating_twice_is_refused(client, session, team):
    case = make_case(session, team["customer"], "ESCALATED", agent=team["agent"])
    sign_in(client, "supervisor@example.com")

    response = client.post(
        f"/api/v1/supervisor/cases/{case.id}/escalate",
        json={"reason": ""},
        headers=csrf(client),
    )

    assert response.status_code == 409


def test_approving_a_resolution_closes_the_case(client, session, team):
    case = make_case(session, team["customer"], "RESOLVED", agent=team["agent"])
    sign_in(client, "supervisor@example.com")

    response = client.post(
        f"/api/v1/supervisor/cases/{case.id}/resolution",
        json={"approve": True},
        headers=csrf(client),
    )

    assert response.status_code == 200
    assert response.json()["data"]["status"] == "CLOSED"


def test_rejecting_a_resolution_sends_the_case_back_to_review(client, session, team):
    case = make_case(session, team["customer"], "RESOLVED", agent=team["agent"])
    sign_in(client, "supervisor@example.com")

    response = client.post(
        f"/api/v1/supervisor/cases/{case.id}/resolution",
        json={"approve": False},
        headers=csrf(client),
    )

    assert response.status_code == 200
    assert response.json()["data"]["status"] == "UNDER_REVIEW"
    assert session.query(AuditLog).filter_by(action="RESOLUTION_REJECTED").count() == 1


def test_a_case_that_is_not_resolved_cannot_be_reviewed(client, session, team):
    case = make_case(session, team["customer"], "UNDER_REVIEW", agent=team["agent"])
    sign_in(client, "supervisor@example.com")

    response = client.post(
        f"/api/v1/supervisor/cases/{case.id}/resolution",
        json={"approve": True},
        headers=csrf(client),
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "NOT_RESOLVED"


def test_the_assignee_email_is_returned_even_when_they_are_no_longer_assignable(
    client, session, team
):
    # The page needs the name of the holder: without it the select falls back to "Unassigned"
    # and the case looks unheld.
    case = make_case(session, team["customer"], "UNDER_REVIEW", agent=team["agent"])
    role = session.query(Role).filter_by(name="CUSTOMER").one()
    team["agent"].role_id = role.id
    session.commit()
    sign_in(client, "supervisor@example.com")

    items = client.get("/api/v1/supervisor/cases").json()["data"]["items"]
    listed = client.get("/api/v1/supervisor/agents").json()["data"]

    row = next(item for item in items if item["case_reference"] == case.case_reference)
    assert row["assigned_agent_id"] == str(team["agent"].id)
    assert row["assigned_agent_email"] == "agent@example.com"
    assert "agent@example.com" not in [person["email"] for person in listed]
