from datetime import UTC, datetime, timedelta
from decimal import Decimal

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
from app.models.transaction import Transaction
from app.models.user import User
from app.services.cases import ALLOWED_TRANSITIONS, can_transition, transition
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

PASSWORD = "correct-horse-battery"


@pytest.fixture
def engine(tmp_path):
    created = make_engine(f"sqlite:///{tmp_path / 'p4.db'}")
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


def make_customer(session, email, transactions=1):
    role = session.query(Role).filter_by(name="CUSTOMER").one()
    user = User(email=email, password_hash=hash_password(PASSWORD), role_id=role.id)
    session.add(user)
    session.flush()
    profile = Customer(user_id=user.id, full_name=email.split("@")[0].title())
    session.add(profile)
    session.flush()
    created = []
    for index in range(transactions):
        row = Transaction(
            customer_id=profile.id,
            transaction_reference=f"TXN-{email}-{index}",
            merchant_name=f"Merchant {index}",
            amount=Decimal("25.00"),
            currency="GBP",
            transaction_date=datetime.now(UTC) - timedelta(days=index + 1),
            status="POSTED",
        )
        session.add(row)
        created.append(row)
    session.commit()
    return user, profile, created


@pytest.fixture
def customer(session):
    return make_customer(session, "c@example.com", transactions=2)


def signed_in(client, email="c@example.com"):
    client.get("/api/v1/auth/csrf")
    client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD}, headers=csrf(client)
    )
    return client


def submit(client, **overrides):
    body = {
        "case_type": "DISPUTE",
        "category": "UNRECOGNISED_TRANSACTION",
        "description": "I do not recognise this charge on my card at all.",
    }
    body.update(overrides)
    return client.post("/api/v1/cases", json=body, headers=csrf(client))


def test_a_dispute_is_created_with_a_reference_and_history(client, session, customer):
    _user, _profile, transactions = customer
    signed_in(client)

    response = submit(client, transaction_id=str(transactions[0].id))

    assert response.status_code == 201, response.text
    body = response.json()["data"]
    assert body["case_reference"].startswith("CASE-")
    assert body["status"] == "SUBMITTED"
    assert session.query(CaseHistory).count() == 1


def test_a_dispute_against_another_customers_transaction_is_a_404(client, session, customer):
    make_customer(session, "other@example.com", transactions=1)
    other_transaction = (
        session.query(Transaction)
        .filter(Transaction.transaction_reference.like("TXN-other@example.com%"))
        .first()
    )
    signed_in(client)

    response = submit(client, transaction_id=str(other_transaction.id))

    assert response.status_code == 404


def test_a_dispute_without_a_transaction_is_refused(client, customer):
    signed_in(client)

    response = submit(client)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "TRANSACTION_REQUIRED"


def test_a_service_request_needs_no_transaction(client, customer):
    signed_in(client)

    response = submit(
        client,
        case_type="SERVICE_REQUEST",
        category="GENERAL_ENQUIRY",
        description="I would like to know how to change my registered address.",
    )

    assert response.status_code == 201
    assert response.json()["data"]["transaction_id"] is None


def test_a_category_from_the_other_type_is_refused(client, customer):
    signed_in(client)

    response = submit(client, case_type="SERVICE_REQUEST", category="DUPLICATE_TRANSACTION")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_CATEGORY"


def test_a_short_description_is_refused(client, customer):
    signed_in(client)

    response = submit(client, description="broken")

    assert response.status_code == 422


def test_case_references_are_unique(client, session, customer):
    _user, _profile, transactions = customer
    signed_in(client)

    first = submit(client, transaction_id=str(transactions[0].id))
    second = submit(client, transaction_id=str(transactions[1].id))

    assert first.json()["data"]["case_reference"] != second.json()["data"]["case_reference"]


def test_an_idempotency_key_returns_the_original_case(client, session, customer):
    _user, _profile, transactions = customer
    signed_in(client)
    body = {
        "case_type": "DISPUTE",
        "category": "UNRECOGNISED_TRANSACTION",
        "description": "I do not recognise this charge on my card at all.",
        "transaction_id": str(transactions[0].id),
    }
    headers = {**csrf(client), "Idempotency-Key": "abc-123"}

    first = client.post("/api/v1/cases", json=body, headers=headers)
    second = client.post("/api/v1/cases", json=body, headers=headers)

    assert first.status_code == 201
    assert second.status_code == 200
    assert first.json()["data"]["case_reference"] == second.json()["data"]["case_reference"]
    assert session.query(Case).count() == 1


def test_the_same_key_with_a_different_body_is_a_conflict(client, customer):
    _user, _profile, transactions = customer
    signed_in(client)
    headers = {**csrf(client), "Idempotency-Key": "abc-456"}
    base = {
        "case_type": "DISPUTE",
        "category": "UNRECOGNISED_TRANSACTION",
        "description": "I do not recognise this charge on my card at all.",
        "transaction_id": str(transactions[0].id),
    }
    client.post("/api/v1/cases", json=base, headers=headers)

    second = client.post(
        "/api/v1/cases",
        json={**base, "description": "A completely different description here."},
        headers=headers,
    )

    assert second.status_code == 409
    assert second.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"


def test_a_customer_cannot_read_another_customers_case(client, session, customer):
    _user, _profile, transactions = customer
    signed_in(client)
    created = submit(client, transaction_id=str(transactions[0].id)).json()["data"]
    make_customer(session, "stranger@example.com", transactions=1)

    signed_in(client, "stranger@example.com")
    response = client.get(f"/api/v1/cases/{created['id']}")

    assert response.status_code == 404


def test_the_history_records_every_transition(session, customer):
    _user, profile, transactions = customer
    case = Case(
        case_reference="CASE-2026-99999",
        customer_id=profile.id,
        case_type="DISPUTE",
        category="OTHER",
        description="A description long enough to pass validation.",
        status="SUBMITTED",
        priority="NORMAL",
    )
    session.add(case)
    session.commit()

    transition(session, case, "ASSIGNED", None, "ASSIGNED")
    transition(session, case, "UNDER_REVIEW", None, "REVIEW_STARTED")
    transition(session, case, "RESOLVED", None, "RESOLVED")
    session.commit()

    rows = session.query(CaseHistory).order_by(CaseHistory.created_at).all()
    assert [row.new_status for row in rows] == ["ASSIGNED", "UNDER_REVIEW", "RESOLVED"]
    assert rows[0].old_status == "SUBMITTED"


def test_an_invalid_transition_is_refused(session, customer):
    from app.core.errors import ApiError

    _user, profile, _transactions = customer
    case = Case(
        case_reference="CASE-2026-99998",
        customer_id=profile.id,
        case_type="DISPUTE",
        category="OTHER",
        description="A description long enough to pass validation.",
        status="SUBMITTED",
        priority="NORMAL",
    )
    session.add(case)
    session.commit()

    # SUBMITTED cannot jump straight to RESOLVED.
    with pytest.raises(ApiError, match="cannot move to"):
        transition(session, case, "RESOLVED", None, "RESOLVED")


def test_a_closed_case_cannot_change(session, customer):
    from app.core.errors import ApiError

    _user, profile, _transactions = customer
    case = Case(
        case_reference="CASE-2026-99997",
        customer_id=profile.id,
        case_type="DISPUTE",
        category="OTHER",
        description="A description long enough to pass validation.",
        status="CLOSED",
        priority="NORMAL",
    )
    session.add(case)
    session.commit()

    with pytest.raises(ApiError, match="closed case"):
        transition(session, case, "UNDER_REVIEW", None, "REOPEN")


def test_the_transition_table_matches_the_specification():
    # The eight statuses, and nothing that leaves CLOSED.
    assert set(ALLOWED_TRANSITIONS) == {
        "SUBMITTED",
        "ASSIGNED",
        "UNDER_REVIEW",
        "AWAITING_CUSTOMER",
        "ESCALATED",
        "RESOLVED",
        "REJECTED",
        "CLOSED",
    }
    assert ALLOWED_TRANSITIONS["CLOSED"] == set()
    assert can_transition("SUBMITTED", "ASSIGNED")
    assert not can_transition("SUBMITTED", "RESOLVED")


def test_the_case_list_is_scoped_to_the_customer(client, session, customer):
    _user, _profile, transactions = customer
    signed_in(client)
    submit(client, transaction_id=str(transactions[0].id))
    make_customer(session, "quiet@example.com", transactions=1)

    signed_in(client, "quiet@example.com")
    body = client.get("/api/v1/cases").json()["data"]

    assert body["total"] == 0


def test_a_reset_rebuilds_every_table(tmp_path):
    # Runs the seed script for real: importing the models in the test would register the
    # tables anyway and prove nothing about what the script does.
    import sqlite3
    import subprocess
    import sys
    from pathlib import Path

    database = tmp_path / "reset.db"
    root = Path(__file__).resolve().parents[2]
    completed = subprocess.run(
        [
            sys.executable,
            str(root / "backend/scripts/seed_demo.py"),
            "--url",
            f"sqlite:///{database}",
            "--reset",
            "--customers",
            "1",
            "--per-customer",
            "1",
        ],
        cwd=root,
        env={**__import__("os").environ, "PYTHONPATH": str(root / "backend")},
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr

    with sqlite3.connect(database) as connection:
        tables = {row[0] for row in connection.execute("select name from sqlite_master")}

    assert {"cases", "case_history", "idempotency_records", "transactions"} <= tables


def test_the_seed_script_imports_every_model():
    from pathlib import Path

    source = Path(__file__).resolve().parents[1] / "scripts" / "seed_demo.py"
    text = source.read_text()

    assert "import app.models" in text


def test_a_deleted_case_does_not_cause_a_reference_collision(session, customer):
    # References came from a row count, so deleting any case reissued an existing number and
    # the next submission failed with an integrity error.
    from app.services.cases import next_reference

    _user, profile, _transactions = customer
    issued = []
    for _ in range(3):
        reference = next_reference(session)
        issued.append(reference)
        session.add(
            Case(
                case_reference=reference,
                customer_id=profile.id,
                case_type="DISPUTE",
                category="OTHER",
                description="A description long enough to pass validation.",
                status="SUBMITTED",
                priority="NORMAL",
            )
        )
        session.flush()
    session.commit()

    session.query(Case).filter_by(case_reference=issued[1]).delete()
    session.commit()

    assert next_reference(session) not in issued
    assert next_reference(session).endswith("00004")
