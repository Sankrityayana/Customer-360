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
    return created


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

        profiles = build(session, args.seed, args.customers, args.per_customer)
        print(f"seeded {len(profiles)} customers")
        for profile in profiles:
            count = session.query(Transaction).filter_by(customer_id=profile.id).count()
            print(f"  {profile.full_name}: {count} transactions")


if __name__ == "__main__":
    main()
