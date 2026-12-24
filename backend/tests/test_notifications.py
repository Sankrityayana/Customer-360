import uuid

import pytest
from app.api.deps import CSRF_COOKIE, CSRF_HEADER
from app.core.security import hash_password
from app.core.settings import get_settings
from app.database.base import Base
from app.database.deps import get_session
from app.database.session import make_engine
from app.main import create_app
from app.models.case import Case
from app.models.customer import Customer
from app.models.notification import Notification
from app.models.role import Role
from app.models.user import User
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

PASSWORD = "correct-horse-battery"


@pytest.fixture
def engine(tmp_path):
    created = make_engine(f"sqlite:///{tmp_path / 'notes.db'}")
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
        "supervisor": make_user(session, "supervisor@example.com", "SUPERVISOR"),
        "other": make_user(session, "other@example.com", "CUSTOMER"),
    }


def test_submitting_a_case_notifies_the_customer(client, session, people):
    sign_in(client, "customer@example.com")

    response = client.post(
        "/api/v1/cases",
        json={"case_type": "SERVICE_REQUEST", "category": "OTHER", "description": "x" * 30},
        headers=csrf(client),
    )

    assert response.status_code == 201
    rows = session.query(Notification).filter_by(user_id=people["customer"].id).all()
    assert [row.title for row in rows] == ["Case submitted"]


def test_claiming_a_case_notifies_the_agent(client, session, people):
    case = make_case(session, people["customer"], "SUBMITTED")
    sign_in(client, "agent@example.com")

    client.post(f"/api/v1/agent/cases/{case.id}/claim", headers=csrf(client))

    rows = session.query(Notification).filter_by(user_id=people["agent"].id).all()
    assert [row.title for row in rows] == ["Case assigned"]


def test_a_status_change_notifies_the_customer(client, session, people):
    case = make_case(session, people["customer"], "ASSIGNED", agent=people["agent"])
    sign_in(client, "agent@example.com")

    client.patch(
        f"/api/v1/agent/cases/{case.id}/status",
        json={"status": "UNDER_REVIEW"},
        headers=csrf(client),
    )

    titles = [
        row.title for row in session.query(Notification).filter_by(user_id=people["customer"].id)
    ]
    assert "Your case is under review" in titles


def test_a_visible_message_notifies_the_customer(client, session, people):
    case = make_case(session, people["customer"], "UNDER_REVIEW", agent=people["agent"])
    sign_in(client, "agent@example.com")

    client.post(
        f"/api/v1/agent/cases/{case.id}/messages",
        json={"body": "We need the receipt.", "is_internal": False},
        headers=csrf(client),
    )

    rows = session.query(Notification).filter_by(user_id=people["customer"].id).all()
    assert [row.title for row in rows] == ["New message on your case"]


def test_an_internal_note_does_not_notify_the_customer(client, session, people):
    case = make_case(session, people["customer"], "UNDER_REVIEW", agent=people["agent"])
    sign_in(client, "agent@example.com")

    client.post(
        f"/api/v1/agent/cases/{case.id}/messages",
        json={"body": "Internal only.", "is_internal": True},
        headers=csrf(client),
    )

    assert session.query(Notification).filter_by(user_id=people["customer"].id).count() == 0


def test_a_customer_reply_notifies_the_agent(client, session, people):
    case = make_case(session, people["customer"], "UNDER_REVIEW", agent=people["agent"])
    sign_in(client, "customer@example.com")

    response = client.post(
        f"/api/v1/customers/me/cases/{case.id}/messages",
        json={"body": "Here is the receipt."},
        headers=csrf(client),
    )

    assert response.status_code == 201
    rows = session.query(Notification).filter_by(user_id=people["agent"].id).all()
    assert [row.title for row in rows] == ["Customer replied"]


def test_a_customer_cannot_reply_on_someone_elses_case(client, session, people):
    case = make_case(session, people["other"], "UNDER_REVIEW", agent=people["agent"])
    sign_in(client, "customer@example.com")

    response = client.post(
        f"/api/v1/customers/me/cases/{case.id}/messages",
        json={"body": "hello"},
        headers=csrf(client),
    )

    assert response.status_code == 404


def test_a_supervisor_assignment_notifies_the_agent(client, session, people):
    case = make_case(session, people["customer"], "SUBMITTED")
    sign_in(client, "supervisor@example.com")

    client.post(
        f"/api/v1/supervisor/cases/{case.id}/assign",
        json={"agent_id": str(people["agent"].id)},
        headers=csrf(client),
    )

    rows = session.query(Notification).filter_by(user_id=people["agent"].id).all()
    assert [row.title for row in rows] == ["Case assigned"]


def test_a_user_sees_only_their_own_notifications(client, session, people):
    session.add(Notification(user_id=people["customer"].id, title="Mine", message="for me"))
    session.add(Notification(user_id=people["other"].id, title="Theirs", message="not mine"))
    session.commit()
    sign_in(client, "customer@example.com")

    body = client.get("/api/v1/notifications").json()["data"]

    assert [row["title"] for row in body["items"]] == ["Mine"]
    assert body["unread"] == 1


def test_marking_read_clears_the_unread_count(client, session, people):
    session.add(Notification(user_id=people["customer"].id, title="One", message="m"))
    session.commit()
    sign_in(client, "customer@example.com")
    row = client.get("/api/v1/notifications").json()["data"]["items"][0]

    client.post(f"/api/v1/notifications/{row['id']}/read", headers=csrf(client))

    assert client.get("/api/v1/notifications").json()["data"]["unread"] == 0


def test_another_users_notification_is_a_404(client, session, people):
    other = Notification(user_id=people["other"].id, title="Theirs", message="m")
    session.add(other)
    session.commit()
    sign_in(client, "customer@example.com")

    response = client.post(f"/api/v1/notifications/{other.id}/read", headers=csrf(client))

    assert response.status_code == 404


def test_read_all_marks_every_unread_one(client, session, people):
    for title in ("One", "Two", "Three"):
        session.add(Notification(user_id=people["customer"].id, title=title, message="m"))
    session.commit()
    sign_in(client, "customer@example.com")

    response = client.post("/api/v1/notifications/read-all", headers=csrf(client))

    assert response.json()["data"]["marked"] == 3
    assert client.get("/api/v1/notifications").json()["data"]["unread"] == 0


def test_signed_out_callers_get_no_notifications(client, people):
    assert client.get("/api/v1/notifications").status_code == 401
