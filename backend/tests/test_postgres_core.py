"""Core flows against a real Postgres.

The analytics module caught a query SQLite accepted and Postgres rejected. These cover the
other services — auth, cases, the agent queue, admin, notifications — on the same database
the deployment uses.
"""

import tempfile

import pgserver
import pytest
from app.api.deps import CSRF_COOKIE, CSRF_HEADER
from app.core.security import hash_password
from app.core.settings import get_settings
from app.database.base import Base
from app.database.deps import get_session
from app.main import create_app
from app.models.audit_log import AuditLog
from app.models.customer import Customer
from app.models.notification import Notification
from app.models.role import Role
from app.models.user import User
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

PASSWORD = "correct-horse-battery"


@pytest.fixture(scope="module")
def pg_engine():
    server = pgserver.get_server(tempfile.mkdtemp())
    engine = create_engine(server.get_uri().replace("postgresql://", "postgresql+psycopg://"))
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def client(pg_engine):
    Base.metadata.drop_all(pg_engine)
    Base.metadata.create_all(pg_engine)
    with Session(pg_engine) as setup:
        for name in ("CUSTOMER", "AGENT", "SUPERVISOR", "ADMIN"):
            setup.add(Role(name=name, description=name))
        setup.commit()
        for email, role_name in (
            ("customer@example.com", "CUSTOMER"),
            ("agent@example.com", "AGENT"),
            ("supervisor@example.com", "SUPERVISOR"),
            ("admin@example.com", "ADMIN"),
        ):
            role = setup.query(Role).filter_by(name=role_name).one()
            user = User(email=email, password_hash=hash_password(PASSWORD), role_id=role.id)
            setup.add(user)
            setup.flush()
            if role_name == "CUSTOMER":
                setup.add(Customer(user_id=user.id, full_name="Customer"))
        setup.commit()

    app = create_app(get_settings())

    def session_override():
        with Session(pg_engine, expire_on_commit=False) as active:
            yield active

    app.dependency_overrides[get_session] = session_override
    return TestClient(app)


def csrf(client):
    values = [cookie.value for cookie in client.cookies.jar if cookie.name == CSRF_COOKIE]
    if values:
        return {CSRF_HEADER: values[-1]}
    client.cookies.set(CSRF_COOKIE, "csrf-value")
    return {CSRF_HEADER: "csrf-value"}


def sign_in(client, email):
    client.get("/api/v1/auth/csrf")
    response = client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD}, headers=csrf(client)
    )
    assert response.status_code == 200, response.text


def test_signing_in_and_reading_a_profile_on_postgres(client):
    sign_in(client, "customer@example.com")

    response = client.get("/api/v1/customers/me")

    assert response.status_code == 200
    assert response.json()["data"]["email"] == "customer@example.com"


def test_raising_a_case_and_claiming_it_on_postgres(client):
    sign_in(client, "customer@example.com")
    created = client.post(
        "/api/v1/cases",
        json={"case_type": "SERVICE_REQUEST", "category": "OTHER", "description": "x" * 30},
        headers=csrf(client),
    )
    assert created.status_code == 201, created.text
    case_id = created.json()["data"]["id"]

    sign_in(client, "agent@example.com")
    claimed = client.post(f"/api/v1/agent/cases/{case_id}/claim", headers=csrf(client))

    assert claimed.status_code == 200, claimed.text
    assert claimed.json()["data"]["status"] == "ASSIGNED"


def test_the_conditional_claim_holds_on_postgres(client):
    sign_in(client, "customer@example.com")
    case_id = client.post(
        "/api/v1/cases",
        json={"case_type": "SERVICE_REQUEST", "category": "OTHER", "description": "x" * 30},
        headers=csrf(client),
    ).json()["data"]["id"]

    sign_in(client, "agent@example.com")
    first = client.post(f"/api/v1/agent/cases/{case_id}/claim", headers=csrf(client))
    second = client.post(f"/api/v1/agent/cases/{case_id}/claim", headers=csrf(client))

    assert first.status_code == 200
    assert second.status_code == 409, "the second claim must lose"


def test_an_admin_role_change_is_audited_on_postgres(client, pg_engine):
    sign_in(client, "admin@example.com")
    with Session(pg_engine) as lookup:
        agent_id = str(lookup.query(User).filter_by(email="agent@example.com").one().id)

    response = client.patch(
        f"/api/v1/admin/users/{agent_id}/role",
        json={"role": "SUPERVISOR"},
        headers=csrf(client),
    )

    assert response.status_code == 200, response.text
    with Session(pg_engine) as lookup:
        assert lookup.query(AuditLog).filter_by(action="ROLE_CHANGED").count() == 1


def test_a_notification_is_written_on_postgres(client, pg_engine):
    sign_in(client, "customer@example.com")
    client.post(
        "/api/v1/cases",
        json={"case_type": "SERVICE_REQUEST", "category": "OTHER", "description": "x" * 30},
        headers=csrf(client),
    )

    with Session(pg_engine) as lookup:
        assert lookup.query(Notification).filter_by(title="Case submitted").count() == 1

    body = client.get("/api/v1/notifications").json()["data"]
    assert body["unread"] == 1


def test_the_supervisor_board_runs_on_postgres(client):
    sign_in(client, "supervisor@example.com")

    response = client.get("/api/v1/supervisor/cases")

    assert response.status_code == 200, response.text
    assert response.json()["data"]["total"] == 0
