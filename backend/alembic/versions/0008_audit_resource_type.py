"""audit resource type

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The spec asks for a resource type on every audit row; the column was never added.
    op.add_column(
        "audit_log",
        sa.Column("resource_type", sa.String(20), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("audit_log", "resource_type")
