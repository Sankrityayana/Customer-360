"""Seed a demo customer base.

Deterministic: the same seed produces the same data, so screenshots, the demo script and the
tests all agree. Amounts, merchants, dates and statuses are shaped to look like a real card
statement rather than uniform noise.
"""

import argparse
import random
import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

# Same reason as alembic/env.py: no PYTHONPATH needed, so nothing shadows an installed package.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app.models  # noqa: F401 - every model, so --reset rebuilds the whole schema
from app.core.security import hash_password
from app.core.settings import get_settings
from app.database.base import Base
from app.database.session import make_engine
from app.models.case import Case
from app.models.case_history import CaseHistory
from app.models.case_message import CaseMessage
from app.models.customer import Customer
from app.models.role import Role
from app.models.transaction import Transaction
from app.models.user import User
from sqlalchemy.orm import Session

# Merchant mix weighted by how often a real statement shows each kind.
MERCHANTS = [
    ("Tesco Express", 0.16, (3, 60)),
    ("Sainsbury's Local", 0.10, (4, 55)),
    ("Transport for London", 0.12, (2, 12)),
    ("Costa Coffee", 0.09, (2, 9)),
    ("Amazon UK", 0.11, (6, 140)),
    ("Boots", 0.06, (3, 45)),
    ("Shell", 0.06, (25, 80)),
    ("Deliveroo", 0.07, (12, 40)),
    ("Netflix", 0.03, (10, 16)),
    ("Spotify", 0.03, (10, 12)),
    ("Vodafone", 0.03, (15, 45)),
    ("British Gas", 0.03, (40, 120)),
    ("John Lewis", 0.04, (20, 220)),
    ("Currys", 0.03, (30, 400)),
    ("Ryanair", 0.02, (45, 320)),
    ("Apple Store", 0.02, (9, 900)),
]

PEOPLE = [
    ("Priya Raman", "07700 900101"),
    ("Daniel Okafor", "07700 900102"),
    ("Meera Nair", "07700 900103"),
    ("Tom Whitfield", "07700 900104"),
    ("Aisha Khan", "07700 900105"),
]


def _pick_merchant(rng: random.Random):
    names = [row[0] for row in MERCHANTS]
    weights = [row[1] for row in MERCHANTS]
    return rng.choices(names, weights=weights, k=1)[0]


def _amount_for(merchant: str, rng: random.Random) -> Decimal:
    for name, _weight, (low, high) in MERCHANTS:
        if name == merchant:
            value = rng.uniform(low, high)
            # Real amounts end in pence, and round numbers are rarer than they look.
            return Decimal(f"{value:.2f}")
    return Decimal("10.00")


STAFF = [
    ("agent@example.com", "AGENT"),
    ("supervisor@example.com", "SUPERVISOR"),
    ("admin@example.com", "ADMIN"),
]


def build(session: Session, seed: int = 7, customers: int = 3, per_customer: int = 18):
    rng = random.Random(seed)
    customer_role = session.query(Role).filter_by(name="CUSTOMER").one()

    # Without staff accounts the agent portal cannot be demonstrated at all.
    for email, role_name in STAFF:
        if session.query(User).filter_by(email=email).first() is None:
            role = session.query(Role).filter_by(name=role_name).one()
            session.add(
                User(email=email, password_hash=hash_password("demo-password-123"), role_id=role.id)
            )
    session.commit()
    now = datetime.now(UTC).replace(microsecond=0)
    created = []

    for index in range(customers):
        name, phone = PEOPLE[index % len(PEOPLE)]
        email = f"{name.split()[0].lower()}.{index}@example.com"
        # Skipping an existing account makes a re-run safe: without this the second run dies
        # on the unique email before it reaches the cases.
        if session.query(User).filter_by(email=email).first() is not None:
            existing_profile = (
                session.query(Customer).join(User).filter(User.email == email).first()
            )
            if existing_profile is not None:
                created.append(existing_profile)
                continue
        user = User(
            email=email,
            password_hash=hash_password("demo-password-123"),
            role_id=customer_role.id,
        )
        session.add(user)
        session.flush()

        profile = Customer(user_id=user.id, full_name=name, phone=phone)
        session.add(profile)
        session.flush()

        for n in range(per_customer):
            merchant = _pick_merchant(rng)
            # Dates spread over six months, weighted towards recent weeks.
            days_ago = int(rng.triangular(0, 180, 20))
            when = now - timedelta(days=days_ago, hours=rng.randint(0, 23))
            status = rng.choices(["POSTED", "PENDING", "REVERSED"], weights=[0.86, 0.09, 0.05])[0]
            session.add(
                Transaction(
                    customer_id=profile.id,
                    transaction_reference=f"TXN-{now:%Y%m%d}-{index}{n:03d}",
                    merchant_name=merchant,
                    amount=_amount_for(merchant, rng),
                    currency="GBP",
                    transaction_date=when,
                    status=status,
                )
            )
        created.append(profile)

    session.commit()
    build_cases(session, created)
    return created


# One case per status, so every screen in the demo has something real to show.
DESCRIPTIONS = [
    "I do not recognise this charge at all. I have not used this merchant before.",
    "This looks like it was charged twice. I only made one purchase and the second is not mine.",
    "The amount taken is higher than the price I agreed to at the till by several pounds.",
    "The service was paid for in advance and never delivered. I would like a refund raised.",
]

CASE_PLAN = [
    ("SUBMITTED", "UNRECOGNISED_TRANSACTION", "HIGH", True, 0),
    ("ASSIGNED", "DUPLICATE_TRANSACTION", "NORMAL", True, 1),
    ("UNDER_REVIEW", "INCORRECT_AMOUNT", "NORMAL", True, 2),
    ("RESOLVED", "SERVICE_NOT_RECEIVED", "LOW", True, 3),
]


def build_cases(session: Session, profiles: list[Customer]) -> None:
    if not profiles:
        return
    year = datetime.now(UTC).year
    agent = session.query(User).filter_by(email="agent@example.com").first()
    existing = session.query(Case).count()
    if existing:
        return

    now = datetime.now(UTC)

    for offset, (status, category, priority, needs_transaction, profile_index) in enumerate(
        CASE_PLAN
    ):
        # Spread the cases over the last two days and give the resolved one a real gap: created
        # and resolved in the same instant makes the dashboard report a median of 0.0 h.
        created_at = now - timedelta(hours=6 * (len(CASE_PLAN) - offset))
        profile = profiles[profile_index % len(profiles)]
        transaction = (
            session.query(Transaction)
            .filter_by(customer_id=profile.id)
            .order_by(Transaction.transaction_date.desc())
            .first()
            if needs_transaction
            else None
        )
        case = Case(
            case_reference=f"CASE-{year}-{offset + 1:05d}",
            customer_id=profile.id,
            transaction_id=transaction.id if transaction else None,
            assigned_agent_id=agent.id if status != "SUBMITTED" and agent else None,
            case_type="DISPUTE",
            category=category,
            description=DESCRIPTIONS[offset % len(DESCRIPTIONS)],
            status=status,
            priority=priority,
            created_at=created_at,
        )
        session.add(case)
        session.flush()

        # A status with no history row is a status nobody can explain later.
        session.add(
            CaseHistory(
                case_id=case.id,
                actor_id=agent.id if agent and status != "SUBMITTED" else None,
                old_status=None,
                new_status="SUBMITTED",
                action="CREATED",
                created_at=created_at,
            )
        )
        if status != "SUBMITTED":
            session.add(
                CaseHistory(
                    case_id=case.id,
                    actor_id=agent.id if agent else None,
                    old_status="SUBMITTED",
                    new_status=status,
                    action=f"STATUS_{status}",
                    created_at=created_at + timedelta(hours=3),
                )
            )
        if status in {"UNDER_REVIEW", "RESOLVED"}:
            session.add(
                CaseMessage(
                    case_id=case.id,
                    author_id=agent.id if agent else None,
                    body="Reviewed the merchant record; waiting on the customer's evidence.",
                    is_internal=True,
                    kind="NOTE",
                )
            )
    session.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed deterministic demo data")
    parser.add_argument(
        "--url",
        default=None,
        help="defaults to the database in .env, so no shell variable is needed",
    )
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--customers", type=int, default=3)
    parser.add_argument("--per-customer", type=int, default=18)
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args()

    url = args.url or get_settings().migration_url
    engine = make_engine(url)
    if args.reset:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        if session.query(Role).count() == 0:
            for name, description in (
                ("CUSTOMER", "Raises and tracks their own cases"),
                ("AGENT", "Works assigned cases"),
                ("SUPERVISOR", "Assigns cases and approves resolutions"),
                ("ADMIN", "Manages users, roles and configuration"),
            ):
                session.add(Role(name=name, description=description))
            session.commit()

        before = session.query(Case).count()
        profiles = build(session, args.seed, args.customers, args.per_customer)
        print(f"seeded {len(profiles)} customers")
        for profile in profiles:
            count = session.query(Transaction).filter_by(customer_id=profile.id).count()
            print(f"  {profile.full_name}: {count} transactions")

        staff = (
            session.query(User)
            .filter(
                User.role_id.in_(
                    session.query(Role.id).filter(Role.name.in_(["AGENT", "SUPERVISOR", "ADMIN"]))
                )
            )
            .count()
        )
        cases = session.query(Case).count()
        print(f"staff accounts: {staff}")
        if cases == before:
            print(f"cases: {cases} already present, none added")
        else:
            print(f"cases: {cases} ({cases - before} new)")


if __name__ == "__main__":
    main()
