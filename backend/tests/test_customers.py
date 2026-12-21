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
from app.models.customer import Customer
from app.models.role import Role
from app.models.transaction import Transaction
from app.models.user import User
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

PASSWORD = "correct-horse-battery"


@pytest.fixture
def engine(tmp_path):
    created = make_engine(f"sqlite:///{tmp_path / 'p3.db'}")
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


def make_customer(session, email, name="Test Person", transactions=0, when=None):
    role = session.query(Role).filter_by(name="CUSTOMER").one()
    user = User(email=email, password_hash="x", role_id=role.id)
    session.add(user)
    session.flush()
    profile = Customer(user_id=user.id, full_name=name, phone="07700 900000")
    session.add(profile)
    session.flush()
    base = when or datetime.now(UTC) - timedelta(days=10)
    for index in range(transactions):
        session.add(
            Transaction(
                customer_id=profile.id,
                transaction_reference=f"TXN-{email}-{index}",
                merchant_name=f"Merchant {index}",
                amount=Decimal("10.00") + index,
                currency="GBP",
                transaction_date=base + timedelta(days=index),
                status="POSTED",
            )
        )
    session.commit()
    return user, profile


def sign_in(client, email):
    client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD}, headers=csrf(client)
    )
    return client


@pytest.fixture
def two_customers(session):
    first_user, first_profile = make_customer(session, "a@example.com", "Ada", transactions=5)
    second_user, second_profile = make_customer(session, "b@example.com", "Ben", transactions=5)
    return (first_user, first_profile), (second_user, second_profile)


def test_the_profile_comes_from_the_session(client, session, two_customers):
    (first_user, first_profile), _ = two_customers
    # Committed: the request runs in its own session, so an uncommitted change is invisible.
    first_user.password_hash = hash_password(PASSWORD)
    session.commit()
    client.get("/api/v1/auth/csrf")
    sign_in(client, "a@example.com")

    body = client.get("/api/v1/customers/me").json()["data"]

    assert body["id"] == str(first_profile.id)
    assert body["email"] == "a@example.com"


def test_a_customer_sees_only_their_own_transactions(client, session, two_customers):
    (first_user, first_profile), _ = two_customers
    first_user.password_hash = hash_password(PASSWORD)
    session.commit()
    client.get("/api/v1/auth/csrf")
    sign_in(client, "a@example.com")

    body = client.get("/api/v1/customers/me/transactions").json()["data"]

    assert body["total"] == 5
    assert all(
        item["transaction_reference"].startswith("TXN-a@example.com") for item in body["items"]
    )


def test_another_customers_transaction_is_a_404(client, session, two_customers):
    (first_user, first_profile), (_second_user, second_profile) = two_customers
    first_user.password_hash = hash_password(PASSWORD)
    session.commit()
    other = session.query(Transaction).filter_by(customer_id=second_profile.id).first()
    client.get("/api/v1/auth/csrf")
    sign_in(client, "a@example.com")

    response = client.get(f"/api/v1/customers/me/transactions/{other.id}")

    # 404 not 403: confirming the row exists would itself be a leak.
    assert response.status_code == 404


def test_a_profile_update_cannot_change_identity_fields(client, session, two_customers):
    (first_user, _profile), _ = two_customers
    first_user.password_hash = hash_password(PASSWORD)
    session.commit()
    client.get("/api/v1/auth/csrf")
    sign_in(client, "a@example.com")

    response = client.patch(
        "/api/v1/customers/me",
        json={"full_name": "Ada Lovelace", "email": "attacker@example.com", "role": "ADMIN"},
        headers=csrf(client),
    )

    assert response.status_code == 200
    session.expire_all()
    stored = session.query(User).filter_by(email="a@example.com").one()
    assert stored.role.name == "CUSTOMER"
    assert stored.email == "a@example.com"


def test_pagination_does_not_repeat_or_skip(session):
    from app.services.transactions import list_for_customer

    _user, profile = make_customer(session, "page@example.com", transactions=7)

    seen = []
    for offset in (0, 3, 6):
        rows, total = list_for_customer(session, profile.id, limit=3, offset=offset)
        seen.extend(row.id for row in rows)

    assert total == 7
    assert len(seen) == len(set(seen)) == 7


def test_filters_compose(session):
    from app.services.transactions import list_for_customer

    _user, profile = make_customer(session, "filter@example.com", transactions=4)
    rows = session.query(Transaction).filter_by(customer_id=profile.id).all()
    rows[0].status = "PENDING"
    rows[1].merchant_name = "Special Merchant"
    session.commit()

    status_only, _ = list_for_customer(session, profile.id, status="PENDING")
    search_only, _ = list_for_customer(session, profile.id, search="special")
    both, _ = list_for_customer(session, profile.id, status="PENDING", search="special")

    assert len(status_only) == 1
    assert len(search_only) == 1
    assert both == []


def test_an_inverted_date_range_is_refused(session):
    from app.core.errors import ApiError
    from app.services.transactions import list_for_customer

    _user, profile = make_customer(session, "range@example.com", transactions=1)
    now = datetime.now(UTC)

    with pytest.raises(ApiError, match="must not be after"):
        list_for_customer(session, profile.id, date_from=now, date_to=now - timedelta(days=1))


def test_an_unknown_status_is_refused(session):
    from app.core.errors import ApiError
    from app.services.transactions import list_for_customer

    _user, profile = make_customer(session, "status@example.com", transactions=1)

    with pytest.raises(ApiError, match="status must be one of"):
        list_for_customer(session, profile.id, status="NOT_A_STATUS")


def test_the_limit_is_capped(session):
    from app.core.errors import ApiError
    from app.services.transactions import list_for_customer

    _user, profile = make_customer(session, "limit@example.com", transactions=1)

    with pytest.raises(ApiError, match="limit must be between"):
        list_for_customer(session, profile.id, limit=500)


def test_seeded_data_is_valid_and_deterministic(session):
    from scripts.seed_demo import build

    first = build(session, seed=11, customers=2, per_customer=6)
    rows_first = sorted(
        (t.transaction_reference, t.merchant_name, str(t.amount), t.status)
        for t in session.query(Transaction).all()
    )

    session.query(Transaction).delete()
    session.query(Customer).delete()
    session.query(User).delete()
    session.commit()

    build(session, seed=11, customers=2, per_customer=6)
    rows_second = sorted(
        (t.transaction_reference, t.merchant_name, str(t.amount), t.status)
        for t in session.query(Transaction).all()
    )

    assert len(first) == 2
    assert rows_first == rows_second


def test_seeded_amounts_and_dates_are_plausible(session):
    from scripts.seed_demo import build

    build(session, seed=3, customers=2, per_customer=10)
    rows = session.query(Transaction).all()
    # SQLite returns naive datetimes; comparing them to an aware one raises.
    now = datetime.now(UTC).replace(tzinfo=None)

    assert all(row.amount > 0 for row in rows)
    assert all(row.amount == row.amount.quantize(Decimal("0.01")) for row in rows)
    assert all(row.transaction_date.replace(tzinfo=None) <= now for row in rows)
    assert all(len(row.transaction_reference) > 8 for row in rows)
    assert len({row.transaction_reference for row in rows}) == len(rows)
    assert len({row.merchant_name for row in rows}) > 3


def test_pagination_is_stable_when_dates_are_equal(session):
    # Ordering by date alone lets rows on the same day swap between pages, so a customer
    # scrolling sees duplicates and misses others.
    from app.services.transactions import list_for_customer

    _user, profile = make_customer(session, "same-day@example.com", transactions=1)
    same = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    for index in range(6):
        session.add(
            Transaction(
                customer_id=profile.id,
                transaction_reference=f"TXN-SAME-{index}",
                merchant_name="Same Day Merchant",
                amount=Decimal("5.00"),
                currency="GBP",
                transaction_date=same,
                status="POSTED",
            )
        )
    session.commit()

    seen = []
    for offset in (0, 2, 4):
        rows, _total = list_for_customer(session, profile.id, limit=2, offset=offset)
        seen.extend(row.id for row in rows)

    assert len(seen) == len(set(seen)) == 6


def test_a_profile_update_actually_changes_the_fields(client, session, two_customers):
    (first_user, first_profile), _ = two_customers
    first_user.password_hash = hash_password(PASSWORD)
    session.commit()
    client.get("/api/v1/auth/csrf")
    sign_in(client, "a@example.com")

    response = client.patch(
        "/api/v1/customers/me",
        json={"full_name": "Ada Lovelace", "phone": "07700 900999"},
        headers=csrf(client),
    )

    assert response.status_code == 200
    session.expire_all()
    stored = session.get(Customer, first_profile.id)
    assert stored.full_name == "Ada Lovelace"
    assert stored.phone == "07700 900999"


def test_a_corrupted_hash_is_a_failed_login_not_a_500(client, session, two_customers):
    (first_user, _profile), _ = two_customers
    first_user.password_hash = "not-a-valid-argon2-hash"
    session.commit()
    client.get("/api/v1/auth/csrf")

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "a@example.com", "password": PASSWORD},
        headers=csrf(client),
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_verify_password_returns_false_for_a_corrupted_hash():
    from app.core.security import verify_password

    assert verify_password("anything", "garbage") is False


def test_registration_creates_a_customer_profile(client, session):
    # Without this, a new account 404s on every /customers/me route — the first thing a new
    # user would see is an error.
    client.get("/api/v1/auth/csrf")
    client.post(
        "/api/v1/auth/register",
        json={"email": "newcomer@example.com", "password": PASSWORD},
        headers=csrf(client),
    )
    client.post(
        "/api/v1/auth/login",
        json={"email": "newcomer@example.com", "password": PASSWORD},
        headers=csrf(client),
    )

    response = client.get("/api/v1/customers/me")

    assert response.status_code == 200, response.text
    body = response.json()["data"]
    assert body["full_name"] == "Newcomer"
    assert body["email"] == "newcomer@example.com"


def test_a_registered_customer_starts_with_no_transactions(client, session):
    client.get("/api/v1/auth/csrf")
    client.post(
        "/api/v1/auth/register",
        json={"email": "empty@example.com", "password": PASSWORD},
        headers=csrf(client),
    )
    client.post(
        "/api/v1/auth/login",
        json={"email": "empty@example.com", "password": PASSWORD},
        headers=csrf(client),
    )

    body = client.get("/api/v1/customers/me/transactions").json()["data"]

    assert body["total"] == 0
    assert body["items"] == []
