import uuid
from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

CASE_TYPES = ("DISPUTE", "SERVICE_REQUEST")
CASE_STATUSES = (
    "SUBMITTED",
    "ASSIGNED",
    "UNDER_REVIEW",
    "AWAITING_CUSTOMER",
    "ESCALATED",
    "RESOLVED",
    "REJECTED",
    "CLOSED",
)
DISPUTE_CATEGORIES = (
    "UNRECOGNISED_TRANSACTION",
    "DUPLICATE_TRANSACTION",
    "INCORRECT_AMOUNT",
    "SERVICE_NOT_RECEIVED",
    "REFUND_NOT_RECEIVED",
    "OTHER",
)
REQUEST_CATEGORIES = (
    "ACCOUNT_INFORMATION",
    "PROFILE_UPDATE",
    "GENERAL_ENQUIRY",
    "TECHNICAL_SUPPORT",
    "COMPLAINT",
    "OTHER",
)


class Case(Base):
    __tablename__ = "cases"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_reference: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("customers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True
    )
    assigned_agent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    case_type: Mapped[str] = mapped_column(String(20), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    priority: Mapped[str] = mapped_column(String(10), nullable=False, default="NORMAL")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
        index=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    history: Mapped[list["CaseHistory"]] = relationship(back_populates="case")  # noqa: F821

    __table_args__ = (
        CheckConstraint(
            "status in ('SUBMITTED','ASSIGNED','UNDER_REVIEW','AWAITING_CUSTOMER',"
            "'ESCALATED','RESOLVED','REJECTED','CLOSED')",
            name="ck_case_status",
        ),
        CheckConstraint("case_type in ('DISPUTE','SERVICE_REQUEST')", name="ck_case_type"),
        CheckConstraint("priority in ('LOW','NORMAL','HIGH')", name="ck_case_priority"),
    )
