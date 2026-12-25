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
from app.models.case_message import CaseMessage
from app.models.customer import Customer
from app.models.role import Role
from app.models.transaction import Transaction
from app.models.user import User
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

PASSWORD = "correct-horse-battery"


@pytest.fixture
def engine(tmp_path):
    created = make_engine(f"sqlite:///{tmp_path / 'p6.db'}")
    Base.metadata.create_all(created)
    yield created
    created.dispose()


@pytest.fixture
def session(engine):
    with Session(engine) as active:
        for name in ("CUSTOMER", "AGENT", "SUPERVISOR", "ADMIN"):
            active.add(Role(name=name, description=name))
        active.commit()
        yield active


@pytest.fixture
def client(engine):
    app = create_app(get_settings())

    def session_override():
        with Session(engine) as active:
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


def make_case(session, customer_user, status="SUBMITTED", reference=None):
    profile = session.query(Customer).filter_by(user_id=customer_user.id).one()
    case = Case(
        case_reference=reference or f"CASE-2026-{uuid.uuid4().hex[:5]}",
        customer_id=profile.id,
        case_type="DISPUTE",
        category="OTHER",
        description="A description long enough to pass validation.",
        status=status,
        priority="NORMAL",
    )
    session.add(case)
    session.commit()
    return case


def sign_in(client, email):
    client.get("/api/v1/auth/csrf")
    client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD}, headers=csrf(client)
    )
    return client


@pytest.fixture
def actors(session):
    customer = make_user(session, "customer@example.com", "CUSTOMER")
    agent = make_user(session, "agent@example.com", "AGENT")
    other_agent = make_user(session, "other@example.com", "AGENT")
    supervisor = make_user(session, "super@example.com", "SUPERVISOR")
    return customer, agent, other_agent, supervisor


def test_the_queue_lists_only_unclaimed_submitted_cases(client, session, actors):
    customer, _agent, _other, _super = actors
    open_case = make_case(session, customer)
    make_case(session, customer, status="ASSIGNED")

    sign_in(client, "agent@example.com")
    body = client.get("/api/v1/agent/queue").json()["data"]

    assert body["total"] == 1
    assert body["items"][0]["id"] == str(open_case.id)


def test_claiming_assigns_the_agent_and_records_history(client, session, actors):
    customer, agent, _other, _super = actors
    case = make_case(session, customer)
    sign_in(client, "agent@example.com")

    response = client.post(f"/api/v1/agent/cases/{case.id}/claim", headers=csrf(client))

    assert response.status_code == 200, response.text
    session.expire_all()
    stored = session.get(Case, case.id)
    assert stored.assigned_agent_id == agent.id
    assert stored.status == "ASSIGNED"


def test_two_agents_cannot_claim_the_same_case(client, session, actors):
    customer, _agent, _other, _super = actors
    case = make_case(session, customer)

    sign_in(client, "agent@example.com")
    first = client.post(f"/api/v1/agent/cases/{case.id}/claim", headers=csrf(client))
    sign_in(client, "other@example.com")
    second = client.post(f"/api/v1/agent/cases/{case.id}/claim", headers=csrf(client))

    assert first.status_code == 200
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "ALREADY_CLAIMED"


def test_a_customer_cannot_reach_any_agent_route(client, session, actors):
    customer, _agent, _other, _super = actors
    case = make_case(session, customer)
    sign_in(client, "customer@example.com")

    assert client.get("/api/v1/agent/queue").status_code == 403
    assert (
        client.post(f"/api/v1/agent/cases/{case.id}/claim", headers=csrf(client)).status_code == 403
    )


def test_an_agent_cannot_open_another_agents_case(client, session, actors):
    customer, _agent, _other, _super = actors
    case = make_case(session, customer, status="ASSIGNED")
    case.assigned_agent_id = actors[1].id
    session.commit()
    sign_in(client, "other@example.com")

    assert client.get(f"/api/v1/agent/cases/{case.id}").status_code == 403


def test_a_supervisor_can_open_any_case(client, session, actors):
    customer, agent, _other, _super = actors
    case = make_case(session, customer, status="ASSIGNED")
    case.assigned_agent_id = agent.id
    session.commit()
    sign_in(client, "super@example.com")

    assert client.get(f"/api/v1/agent/cases/{case.id}").status_code == 200


def test_an_internal_note_is_never_visible_to_the_customer(client, session, actors):
    customer, _agent, _other, _super = actors
    case = make_case(session, customer)
    sign_in(client, "agent@example.com")
    client.post(f"/api/v1/agent/cases/{case.id}/claim", headers=csrf(client))
    client.post(
        f"/api/v1/agent/cases/{case.id}/messages",
        json={
            "body": "Internal: this customer has disputed three times before.",
            "is_internal": True,
        },
        headers=csrf(client),
    )

    sign_in(client, "customer@example.com")
    body = client.get(f"/api/v1/customers/me/cases/{case.id}/messages").json()["data"]

    assert body == []


def test_a_customer_visible_message_reaches_the_customer(client, session, actors):
    customer, _agent, _other, _super = actors
    case = make_case(session, customer)
    sign_in(client, "agent@example.com")
    client.post(f"/api/v1/agent/cases/{case.id}/claim", headers=csrf(client))
    client.post(
        f"/api/v1/agent/cases/{case.id}/messages",
        json={
            "body": "We are reviewing your dispute and will reply within two days.",
            "is_internal": False,
        },
        headers=csrf(client),
    )

    sign_in(client, "customer@example.com")
    body = client.get(f"/api/v1/customers/me/cases/{case.id}/messages").json()["data"]

    assert len(body) == 1
    assert body[0]["kind"] == "MESSAGE"


def test_the_agent_detail_shows_both_kinds(client, session, actors):
    customer, _agent, _other, _super = actors
    case = make_case(session, customer)
    sign_in(client, "agent@example.com")
    client.post(f"/api/v1/agent/cases/{case.id}/claim", headers=csrf(client))
    client.post(
        f"/api/v1/agent/cases/{case.id}/messages",
        json={"body": "Internal note about this case.", "is_internal": True},
        headers=csrf(client),
    )
    client.post(
        f"/api/v1/agent/cases/{case.id}/messages",
        json={"body": "A message the customer will see here.", "is_internal": False},
        headers=csrf(client),
    )

    detail = client.get(f"/api/v1/agent/cases/{case.id}").json()["data"]

    assert len(detail["messages"]) == 2
    assert {row["is_internal"] for row in detail["messages"]} == {True, False}


def test_a_status_change_writes_history(client, session, actors):
    customer, _agent, _other, _super = actors
    case = make_case(session, customer)
    sign_in(client, "agent@example.com")
    client.post(f"/api/v1/agent/cases/{case.id}/claim", headers=csrf(client))

    response = client.patch(
        f"/api/v1/agent/cases/{case.id}/status",
        json={"status": "UNDER_REVIEW"},
        headers=csrf(client),
    )

    assert response.status_code == 200
    detail = client.get(f"/api/v1/agent/cases/{case.id}").json()["data"]
    assert [row["new_status"] for row in detail["history"]] == ["ASSIGNED", "UNDER_REVIEW"]


def test_an_invalid_transition_is_refused_over_http(client, session, actors):
    customer, _agent, _other, _super = actors
    case = make_case(session, customer)
    sign_in(client, "agent@example.com")
    client.post(f"/api/v1/agent/cases/{case.id}/claim", headers=csrf(client))

    # ASSIGNED cannot jump straight to RESOLVED; only UNDER_REVIEW can resolve a case.
    response = client.patch(
        f"/api/v1/agent/cases/{case.id}/status",
        json={"status": "RESOLVED"},
        headers=csrf(client),
    )

    assert response.status_code == 409


def test_a_closed_case_refuses_new_notes(client, session, actors):
    customer, agent, _other, _super = actors
    case = make_case(session, customer, status="ASSIGNED")
    case.assigned_agent_id = agent.id
    case.status = "CLOSED"
    session.commit()
    sign_in(client, "agent@example.com")

    response = client.post(
        f"/api/v1/agent/cases/{case.id}/messages",
        json={"body": "One more note on a closed case.", "is_internal": True},
        headers=csrf(client),
    )

    assert response.status_code == 409


def test_the_queue_paginates_without_repeating(client, session, actors):
    customer, _agent, _other, _super = actors
    for _ in range(5):
        make_case(session, customer)
    sign_in(client, "agent@example.com")

    seen = []
    for offset in (0, 2, 4):
        body = client.get(f"/api/v1/agent/queue?limit=2&offset={offset}").json()["data"]
        seen.extend(row["id"] for row in body["items"])

    assert len(seen) == len(set(seen)) == 5


def test_my_cases_shows_only_mine(client, session, actors):
    customer, agent, other_agent, _super = actors
    mine = make_case(session, customer, status="ASSIGNED")
    mine.assigned_agent_id = agent.id
    theirs = make_case(session, customer, status="ASSIGNED")
    theirs.assigned_agent_id = other_agent.id
    session.commit()

    sign_in(client, "agent@example.com")
    body = client.get("/api/v1/agent/cases").json()["data"]

    assert body["total"] == 1
    assert body["items"][0]["id"] == str(mine.id)


def test_a_note_without_csrf_is_refused(client, session, actors):
    customer, agent, _other, _super = actors
    case = make_case(session, customer, status="ASSIGNED")
    case.assigned_agent_id = agent.id
    session.commit()
    sign_in(client, "agent@example.com")

    response = client.post(
        f"/api/v1/agent/cases/{case.id}/messages",
        json={"body": "A note without the header.", "is_internal": True},
    )

    assert response.status_code == 403


def test_the_queue_excludes_a_submitted_case_that_already_has_an_agent(client, session, actors):
    # A supervisor can assign a case without moving its status, so "submitted" alone is not
    # enough to mean "unclaimed".
    customer, agent, _other, _super = actors
    make_case(session, customer)
    taken = make_case(session, customer)
    taken.assigned_agent_id = agent.id
    session.commit()
    sign_in(client, "agent@example.com")

    body = client.get("/api/v1/agent/queue").json()["data"]

    assert body["total"] == 1
    assert str(taken.id) not in [row["id"] for row in body["items"]]


def test_the_seed_creates_staff_accounts(session):
    # Without them the agent portal cannot be demonstrated: no account, no queue to show.
    from scripts.seed_demo import STAFF, build

    build(session, seed=5, customers=1, per_customer=1)

    created = {user.email: user.role.name for user in session.query(User).all()}
    for email, role_name in STAFF:
        assert created.get(email) == role_name, f"{email} was not seeded as {role_name}"


def test_the_shell_links_the_agent_portal_for_staff():
    from pathlib import Path

    shell = (Path(__file__).resolve().parents[2] / "frontend/components/AppShell.tsx").read_text()

    assert 'href: "/agent"' in shell
    assert 'href: "/admin"' in shell, "the admin portal needs a way in too"
    assert "STAFF_ROLES" in shell and "ADMIN_ROLES" in shell
    # Staff must not fall through to the customer links: those routes 404 for them.
    assert "CUSTOMER_LINKS]" not in shell


def test_a_staff_account_has_no_customer_profile(client, session, actors):
    # This is why the shell gives staff a different menu: every customer route would 404.
    _customer, _agent, _other, _super = actors
    sign_in(client, "agent@example.com")

    assert client.get("/api/v1/customers/me").status_code == 404
    assert client.get("/api/v1/customers/me/transactions").status_code == 404
    assert client.get("/api/v1/cases").status_code == 404


def test_the_seed_gives_every_screen_something_to_show(session):
    # A demo on an empty database opens with two empty panels, which is the worst first
    # impression the agent portal can make.
    from scripts.seed_demo import build

    build(session, seed=9, customers=3, per_customer=4)

    cases = session.query(Case).all()
    statuses = {case.status for case in cases}
    unclaimed = [
        case for case in cases if case.status == "SUBMITTED" and not case.assigned_agent_id
    ]

    assert {"SUBMITTED", "ASSIGNED", "UNDER_REVIEW", "RESOLVED"} <= statuses
    assert len(unclaimed) >= 1, "the queue needs at least one case to claim"
    assert session.query(CaseMessage).count() >= 1, "the notes panel needs content"


def test_the_seed_can_run_twice_without_crashing_or_duplicating(session):
    # The second run used to die on the unique customer email, which meant the "cases already
    # present" path could never be reached from the command line.
    from scripts.seed_demo import build

    build(session, seed=4, customers=2, per_customer=3)
    first = (session.query(User).count(), session.query(Case).count())

    build(session, seed=4, customers=2, per_customer=3)
    second = (session.query(User).count(), session.query(Case).count())

    assert first == second, "a second seed run changed the row counts"


def test_no_case_disputes_a_transaction_that_did_not_exist_yet(session):
    # The case builder took the customer's newest transaction; when the case was older than
    # that charge, the dispute was raised against something that had not happened.
    from scripts.seed_demo import build

    build(session, seed=7, customers=40, per_customer=12, cases=60)

    rows = session.execute(
        select(Transaction.transaction_date, Case.created_at)
        .join(Case, Case.transaction_id == Transaction.id)
        .where(Transaction.transaction_date > Case.created_at)
    ).all()

    assert rows == [], f"{len(rows)} cases dispute a transaction dated after the case"


def test_the_name_pool_is_finite_and_says_so():
    # Asking for more customers than there are unique names hung the loop for ever.
    from scripts.seed_demo import LAST_NAMES, NAME_CAPACITY, people

    assert len(LAST_NAMES) == len(set(LAST_NAMES)), "a surname is listed twice"
    names = [name for name, _phone in people(250)]
    assert len(set(names)) == 250
    assert len({phone for _name, phone in people(250)}) == 250

    # Exactly the advertised capacity has to work: an earlier bound was eight too high and
    # asking for it hung.
    full = people(NAME_CAPACITY)
    assert len({name for name, _phone in full}) == NAME_CAPACITY
    assert len({phone for _name, phone in full}) == NAME_CAPACITY

    with pytest.raises(ValueError, match="unique customers"):
        people(NAME_CAPACITY + 1)
