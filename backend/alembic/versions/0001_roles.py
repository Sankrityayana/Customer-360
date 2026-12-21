"""roles, the reference table auth depends on

Revision ID: 0001
Revises:
Create Date: 2026-12-21
"""

import uuid
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

ROLES = [
    ("CUSTOMER", "Raises and tracks their own cases"),
    ("AGENT", "Works assigned cases"),
    ("SUPERVISOR", "Assigns cases and approves resolutions"),
    ("ADMIN", "Manages users, roles and configuration"),
]


def upgrade() -> None:
    roles = op.create_table(
        "roles",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(length=32), nullable=False, unique=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    # Reference data, not test data: the four roles are part of the schema's contract.
    op.bulk_insert(
        roles,
        [
            {
                "id": uuid.uuid4(),
                "name": name,
                "description": description,
                "created_at": datetime.now(UTC),
            }
            for name, description in ROLES
        ],
    )


def downgrade() -> None:
    op.drop_table("roles")
