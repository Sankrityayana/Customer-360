"""Every model, imported once.

Alembic and the seed script both build the schema from Base.metadata, so both must see every
table. Importing them individually meant a new model could be silently missing from a reset.
"""

from app.models.audit_log import AuditLog  # noqa: F401
from app.models.case import Case
from app.models.case_attachment import CaseAttachment  # noqa: F401
from app.models.case_history import CaseHistory
from app.models.case_message import CaseMessage
from app.models.customer import Customer
from app.models.idempotency import IdempotencyRecord
from app.models.notification import Notification  # noqa: F401
from app.models.refresh import RefreshToken
from app.models.reset import PasswordResetToken
from app.models.role import Role
from app.models.transaction import Transaction
from app.models.user import User

__all__ = [
    "Case",
    "CaseAttachment",
    "CaseHistory",
    "CaseMessage",
    "Customer",
    "IdempotencyRecord",
    "Notification",
    "PasswordResetToken",
    "RefreshToken",
    "Role",
    "Transaction",
    "User",
]
