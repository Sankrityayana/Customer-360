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
    ("Sam Osei", "07700 900106"),
    ("Lena Fischer", "07700 900107"),
    ("Ravi Patel", "07700 900108"),
]


# 250 customers need 250 distinct names; these two lists combine into 2,500 unique pairs.
FIRST_NAMES = [
    "Priya",
    "Daniel",
    "Meera",
    "Tom",
    "Aisha",
    "Sam",
    "Lena",
    "Ravi",
    "Grace",
    "Omar",
    "Sofia",
    "Jonas",
    "Amara",
    "Hugo",
    "Nadia",
    "Felix",
    "Imani",
    "Marco",
    "Yuki",
    "Elena",
    "Kwame",
    "Ines",
    "Tariq",
    "Zofia",
    "Dev",
    "Nora",
    "Idris",
    "Clara",
    "Sanjay",
    "Leila",
    "Peter",
    "Ruth",
    "Milo",
    "Anika",
    "Joel",
    "Freya",
    "Ali",
    "Bianca",
    "Caleb",
    "Dara",
    "Emeka",
    "Farah",
    "Gareth",
    "Hana",
    "Ivan",
    "Jaya",
    "Kofi",
    "Lucia",
    "Mateo",
    "Nia",
]
LAST_NAMES = [
    "Raman",
    "Okafor",
    "Nair",
    "Whitfield",
    "Khan",
    "Osei",
    "Fischer",
    "Patel",
    "Bennett",
    "Haddad",
    "Rossi",
    "Larsen",
    "Mensah",
    "Silva",
    "Karimi",
    "Weber",
    "Adeyemi",
    "Conti",
    "Tanaka",
    "Petrova",
    "Boateng",
    "Almeida",
    "Rahman",
    "Nowak",
    "Sharma",
    "Lindqvist",
    "Diallo",
    "Moreau",
    "Iyer",
    "Hassan",
    "Kowalski",
    "Mbeki",
    "Novak",
    "Chowdhury",
    "Ferreira",
    "Andersen",
    "Yilmaz",
    "Costa",
    "Brennan",
    "Sato",
    "Owusu",
    "Bakker",
    "Kaur",
    "Achebe",
    "Dube",
    "Vargas",
    "Nakamura",
    "Ibrahim",
    "Sullivan",
    "Marsh",
]


def _all_people() -> list[tuple[str, str]]:
    """Every unique customer the name lists can produce, the eight named ones first.

    Built once rather than searched for: the eight named customers are themselves first-and-last
    pairs, so the pool is smaller than firsts x lasts and a guessed bound was eight too high.
    """
    named = list(PEOPLE)
    seen = {name for name, _phone in named}
    for index in range(len(FIRST_NAMES) * len(LAST_NAMES)):
        first = FIRST_NAMES[index % len(FIRST_NAMES)]
        last = LAST_NAMES[(index // len(FIRST_NAMES)) % len(LAST_NAMES)]
        name = f"{first} {last}"
        if name not in seen:
            seen.add(name)
            named.append((name, f"07700 {900101 + len(named)}"))
    return named


_ALL_PEOPLE = _all_people()
NAME_CAPACITY = len(_ALL_PEOPLE)


def people(count: int) -> list[tuple[str, str]]:
    """A unique name and phone number per customer, the eight named ones first."""
    if count > NAME_CAPACITY:
        # Without this the caller would wait for a name that does not exist.
        raise ValueError(
            f"at most {NAME_CAPACITY} unique customers are available, asked for {count}"
        )
    return _ALL_PEOPLE[:count]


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


DEFAULT_AGENTS = 6


def staff_accounts(agents: int = DEFAULT_AGENTS) -> list[tuple[str, str]]:
    accounts = [("agent@example.com", "AGENT")] if agents >= 1 else []
    accounts += [(f"agent{n}@example.com", "AGENT") for n in range(2, agents + 1)]
    accounts += [("supervisor@example.com", "SUPERVISOR"), ("admin@example.com", "ADMIN")]
    return accounts


STAFF = staff_accounts()


def build(
    session: Session,
    seed: int = 7,
    customers: int = 250,
    per_customer: int = 24,
    cases: int = 200,
    agents: int = DEFAULT_AGENTS,
):
    rng = random.Random(seed)
    customer_role = session.query(Role).filter_by(name="CUSTOMER").one()

    # Without staff accounts the agent portal cannot be demonstrated at all.
    for email, role_name in staff_accounts(agents):
        if session.query(User).filter_by(email=email).first() is None:
            role = session.query(Role).filter_by(name=role_name).one()
            session.add(
                User(email=email, password_hash=hash_password("demo-password-123"), role_id=role.id)
            )
    session.commit()
    now = datetime.now(UTC).replace(microsecond=0)
    created = []

    for index, (name, phone) in enumerate(people(customers)):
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
    build_cases(session, created, cases)
    return created


# One case per status, so every screen in the demo has something real to show.
DESCRIPTIONS = [
    "I do not recognise this charge at all. I have not used this merchant before.",
    "This looks like it was charged twice. I only made one purchase and the second is not mine.",
    "The amount taken is higher than the price I agreed to at the till by several pounds.",
    "The service was paid for in advance and never delivered. I would like a refund raised.",
]

# How many cases in each status. Every status is represented, so each screen in the demo and
# each bar in the analytics has something real behind it.
# The mix of statuses, as shares of the requested case count. Every status is present, so
# each screen in the demo and each bar in the analytics has something real behind it.
CASE_MIX = [
    ("SUBMITTED", 0.125),
    ("ASSIGNED", 0.125),
    ("UNDER_REVIEW", 0.175),
    ("AWAITING_CUSTOMER", 0.125),
    ("ESCALATED", 0.10),
    ("RESOLVED", 0.15),
    ("REJECTED", 0.075),
    ("CLOSED", 0.125),
]

# Hours from creation to the resolution decision, cycled: a spread, not one repeated number.
RESOLUTION_HOURS = [2, 3, 4, 6, 8, 12, 18, 24, 36, 48]
DISPUTE_CATEGORY = [
    "UNRECOGNISED_TRANSACTION",
    "DUPLICATE_TRANSACTION",
    "INCORRECT_AMOUNT",
    "SERVICE_NOT_RECEIVED",
    "REFUND_NOT_RECEIVED",
]

# Cases are spread over this many days, so the fourteen-day volume chart has a shape.
CASE_SPAN_DAYS = 12


def status_counts(total: int) -> list[tuple[str, int]]:
    counts = [(status, int(total * share)) for status, share in CASE_MIX]
    # Rounding leaves a few cases over; they go to the largest status so the total is exact.
    remainder = total - sum(count for _status, count in counts)
    if remainder:
        biggest = max(counts, key=lambda item: item[1])[0]
        counts = [(s, c + remainder if s == biggest else c) for s, c in counts]
    return counts


def build_cases(session: Session, profiles: list[Customer], total: int = 200) -> None:
    if not profiles or total <= 0:
        return
    year = datetime.now(UTC).year
    agents = sorted(
        session.query(User).filter(User.email.like("agent%@example.com")).all(),
        key=lambda user: (len(user.email), user.email),
    )
    existing = session.query(Case).count()
    if existing:
        return

    now = datetime.now(UTC)
    span_hours = CASE_SPAN_DAYS * 24
    index = 0
    for status, count in status_counts(total):
        for _ in range(count):
            # Evenly across the last twelve days, newest first.
            offset = span_hours * index / max(total - 1, 1)
            created_at = now - timedelta(hours=1 + offset)
            profile = profiles[index % len(profiles)]
            dispute = index % 4 != 3
            transaction = (
                session.query(Transaction)
                .filter(
                    Transaction.customer_id == profile.id,
                    # The charge has to exist when the dispute is raised; the newest transaction
                    # may well be later than the case.
                    Transaction.transaction_date <= created_at,
                )
                .order_by(Transaction.transaction_date.desc())
                .first()
                if dispute
                else None
            )
            if dispute and transaction is None:
                # Nothing to dispute yet: the case becomes a service request instead.
                dispute = False
            agent = None if status == "SUBMITTED" or not agents else agents[index % len(agents)]
            resolved_at = None
            closed_at = None
            if status in {"RESOLVED", "CLOSED"}:
                age_hours = (now - created_at).total_seconds() / 3600
                # Never longer than the case has existed, or the history would be in the future.
                hours = min(RESOLUTION_HOURS[index % len(RESOLUTION_HOURS)], age_hours * 0.8)
                resolved_at = created_at + timedelta(hours=hours)
                if status == "CLOSED":
                    closed_at = min(resolved_at + timedelta(hours=2), now)
            case = Case(
                case_reference=f"CASE-{year}-{index + 1:05d}",
                customer_id=profile.id,
                transaction_id=transaction.id if transaction else None,
                assigned_agent_id=agent.id if agent else None,
                case_type="DISPUTE" if dispute else "SERVICE_REQUEST",
                category=DISPUTE_CATEGORY[index % len(DISPUTE_CATEGORY)]
                if dispute
                else "GENERAL_ENQUIRY",
                description=DESCRIPTIONS[index % len(DESCRIPTIONS)],
                status=status,
                priority=("HIGH", "NORMAL", "LOW")[index % 3],
                created_at=created_at,
                closed_at=closed_at,
            )
            session.add(case)
            session.flush()

            # A status with no history row is a status nobody can explain later.
            session.add(
                CaseHistory(
                    case_id=case.id,
                    actor_id=agent.id if agent else None,
                    old_status=None,
                    new_status="SUBMITTED",
                    action="CREATED",
                    created_at=created_at,
                )
            )
            if resolved_at is not None:
                session.add(
                    CaseHistory(
                        case_id=case.id,
                        actor_id=agent.id if agent else None,
                        old_status="UNDER_REVIEW",
                        new_status="RESOLVED",
                        action="STATUS_RESOLVED",
                        created_at=resolved_at,
                    )
                )
                if closed_at is not None:
                    session.add(
                        CaseHistory(
                            case_id=case.id,
                            actor_id=agent.id if agent else None,
                            old_status="RESOLVED",
                            new_status="CLOSED",
                            action="STATUS_CLOSED",
                            created_at=closed_at,
                        )
                    )
            elif status != "SUBMITTED":
                session.add(
                    CaseHistory(
                        case_id=case.id,
                        actor_id=agent.id if agent else None,
                        old_status="SUBMITTED",
                        new_status=status,
                        action=f"STATUS_{status}",
                        created_at=created_at + timedelta(hours=2),
                    )
                )
            if status in {"UNDER_REVIEW", "RESOLVED", "AWAITING_CUSTOMER"}:
                session.add(
                    CaseMessage(
                        case_id=case.id,
                        author_id=agent.id if agent else None,
                        body="Reviewed the merchant record; waiting on the customer's evidence.",
                        is_internal=True,
                        kind="NOTE",
                    )
                )
            index += 1
    session.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed deterministic demo data")
    parser.add_argument(
        "--url",
        default=None,
        help="defaults to the database in .env, so no shell variable is needed",
    )
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--customers", type=int, default=250)
    parser.add_argument("--per-customer", type=int, default=24)
    parser.add_argument("--cases", type=int, default=200)
    parser.add_argument("--agents", type=int, default=DEFAULT_AGENTS)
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
        profiles = build(
            session, args.seed, args.customers, args.per_customer, args.cases, args.agents
        )
        transactions = session.query(Transaction).count()
        print(f"seeded {len(profiles)} customers, {transactions} transactions")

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
