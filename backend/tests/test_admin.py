import pytest
from app.api.deps import CSRF_COOKIE, CSRF_HEADER
from app.core.security import hash_password
from app.core.settings import get_settings
from app.database.base import Base
from app.database.deps import get_session
from app.database.session import make_engine
from app.main import create_app
from app.models.audit_log import AuditLog
from app.models.customer import Customer
from app.models.role import Role
from app.models.user import User
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

PASSWORD = "correct-horse-battery"


@pytest.fixture
def engine(tmp_path):
    created = make_engine(f"sqlite:///{tmp_path / 'p8.db'}")
    Base.metadata.create_all(created)
    yield created
    created.dispose()


@pytest.fixture
def session(engine):
    # expire_on_commit=False, as the application uses: with the default the loaded role
    # refreshes after commit and hides a stale relationship in the response.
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


@pytest.fixture
def people(session):
    return {
        "admin": make_user(session, "admin@example.com", "ADMIN"),
        "agent": make_user(session, "agent@example.com", "AGENT"),
        "customer": make_user(session, "customer@example.com", "CUSTOMER"),
    }


def test_a_non_admin_cannot_reach_the_admin_routes(client, people):
    sign_in(client, "agent@example.com")

    assert client.get("/api/v1/admin/users").status_code == 403
    assert client.get("/api/v1/admin/audit").status_code == 403


def test_an_admin_lists_the_users(client, people):
    sign_in(client, "admin@example.com")

    response = client.get("/api/v1/admin/users")

    assert response.status_code == 200
    emails = {row["email"] for row in response.json()["data"]["items"]}
    assert {"admin@example.com", "agent@example.com"} <= emails


def test_the_list_can_be_searched(client, people):
    sign_in(client, "admin@example.com")

    response = client.get("/api/v1/admin/users?search=agent@")

    assert [row["email"] for row in response.json()["data"]["items"]] == ["agent@example.com"]


def test_an_admin_changes_a_role_and_it_is_audited(client, session, people):
    sign_in(client, "admin@example.com")
    agent = people["agent"]

    response = client.patch(
        f"/api/v1/admin/users/{agent.id}/role", json={"role": "SUPERVISOR"}, headers=csrf(client)
    )

    assert response.status_code == 200
    assert response.json()["data"]["role"] == "SUPERVISOR"
    rows = session.query(AuditLog).filter(AuditLog.action == "ROLE_CHANGED").all()
    assert len(rows) == 1
    assert rows[0].action == "ROLE_CHANGED"
    assert rows[0].detail == "AGENT -> SUPERVISOR"
    assert rows[0].actor_id == people["admin"].id


def test_an_admin_cannot_change_their_own_role(client, session, people):
    # Locking the last admin out has no recovery path in this application.
    sign_in(client, "admin@example.com")
    admin = people["admin"]

    response = client.patch(
        f"/api/v1/admin/users/{admin.id}/role", json={"role": "AGENT"}, headers=csrf(client)
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "SELF_CHANGE"
    assert session.query(AuditLog).filter(AuditLog.action != "LOGIN").count() == 0, (
        "a refused change must leave no record"
    )


def test_an_admin_cannot_deactivate_themselves(client, session, people):
    sign_in(client, "admin@example.com")
    admin = people["admin"]

    response = client.patch(
        f"/api/v1/admin/users/{admin.id}/active", json={"is_active": False}, headers=csrf(client)
    )

    assert response.status_code == 409
    assert session.query(AuditLog).filter(AuditLog.action != "LOGIN").count() == 0


def test_deactivating_a_user_ends_their_session(client, session, people):
    agent = people["agent"]
    other = TestClient(client.app)
    sign_in(other, "agent@example.com")
    assert other.get("/api/v1/agent/queue").status_code == 200

    sign_in(client, "admin@example.com")
    client.patch(
        f"/api/v1/admin/users/{agent.id}/active", json={"is_active": False}, headers=csrf(client)
    )

    assert other.get("/api/v1/agent/queue").status_code in {401, 403}
    refreshed = other.post("/api/v1/auth/refresh", headers=csrf(other))
    assert refreshed.status_code in {401, 403}, (
        "a revoked refresh token must not revive the session"
    )


def test_a_deactivated_user_cannot_sign_in(client, people):
    agent = people["agent"]
    sign_in(client, "admin@example.com")
    client.patch(
        f"/api/v1/admin/users/{agent.id}/active", json={"is_active": False}, headers=csrf(client)
    )

    fresh = TestClient(client.app)
    fresh.get("/api/v1/auth/csrf")
    response = fresh.post(
        "/api/v1/auth/login",
        json={"email": "agent@example.com", "password": PASSWORD},
        headers=csrf(fresh),
    )

    assert response.status_code == 403


def test_a_change_that_changes_nothing_is_refused_and_not_audited(client, session, people):
    sign_in(client, "admin@example.com")
    agent = people["agent"]

    response = client.patch(
        f"/api/v1/admin/users/{agent.id}/role", json={"role": "AGENT"}, headers=csrf(client)
    )

    assert response.status_code == 409
    assert session.query(AuditLog).filter(AuditLog.action != "LOGIN").count() == 0


def test_an_unknown_role_is_refused(client, session, people):
    sign_in(client, "admin@example.com")

    response = client.patch(
        f"/api/v1/admin/users/{people['agent'].id}/role",
        json={"role": "WIZARD"},
        headers=csrf(client),
    )

    assert response.status_code == 422
    assert session.query(AuditLog).filter(AuditLog.action != "LOGIN").count() == 0


def test_the_audit_list_is_newest_first_and_paginates(client, people):
    sign_in(client, "admin@example.com")
    agent = people["agent"]
    client.patch(
        f"/api/v1/admin/users/{agent.id}/role", json={"role": "SUPERVISOR"}, headers=csrf(client)
    )
    client.patch(
        f"/api/v1/admin/users/{agent.id}/active", json={"is_active": False}, headers=csrf(client)
    )

    response = client.get("/api/v1/admin/audit?limit=1")

    body = response.json()["data"]
    # Two changes plus the admin's own sign-in, which is now audited as well.
    assert body["total"] == 3
    assert len(body["items"]) == 1
    assert body["items"][0]["action"] == "USER_DEACTIVATED", "newest first"


def test_a_session_does_not_come_back_when_the_account_is_reactivated(client, people):
    # is_active alone would let an old refresh token work again the moment the account is
    # re-enabled; revoking on deactivation is what stops that.
    agent = people["agent"]
    other = TestClient(client.app)
    sign_in(other, "agent@example.com")

    sign_in(client, "admin@example.com")
    client.patch(
        f"/api/v1/admin/users/{agent.id}/active", json={"is_active": False}, headers=csrf(client)
    )
    client.patch(
        f"/api/v1/admin/users/{agent.id}/active", json={"is_active": True}, headers=csrf(client)
    )

    revived = other.post("/api/v1/auth/refresh", headers=csrf(other))
    assert revived.status_code in {401, 403}, "an old refresh token must stay dead"


def test_the_seed_creates_an_admin_account(session):
    # Without one the admin portal has nobody to open it, which is how phase 6 shipped.
    from scripts.seed_demo import build

    build(session, seed=3, customers=1, per_customer=1)

    admin = session.query(User).filter_by(email="admin@example.com").one()
    assert admin.role.name == "ADMIN"


def test_a_role_change_takes_effect_on_the_next_request(client, people):
    # The role is read from the database on every request, so a demoted agent must lose access
    # at once rather than when their 15-minute token expires.
    agent = people["agent"]
    other = TestClient(client.app)
    sign_in(other, "agent@example.com")
    assert other.get("/api/v1/agent/queue").status_code == 200

    sign_in(client, "admin@example.com")
    client.patch(
        f"/api/v1/admin/users/{agent.id}/role", json={"role": "CUSTOMER"}, headers=csrf(client)
    )

    assert other.get("/api/v1/agent/queue").status_code == 403
