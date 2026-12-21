import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

TRANSACTION_STATUSES = ("POSTED", "PENDING", "REVERSED")


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("customers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Human-quotable reference: a customer reads it out on the phone, so it is unique and short.
    transaction_reference: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    merchant_name: Mapped[str] = mapped_column(String(160), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="GBP")
    transaction_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )

    customer: Mapped["Customer"] = relationship(back_populates="transactions")  # noqa: F821

    __table_args__ = (
        CheckConstraint(
            "status in ('POSTED', 'PENDING', 'REVERSED')", name="ck_transaction_status"
        ),
        CheckConstraint("amount > 0", name="ck_transaction_amount_positive"),
    )
