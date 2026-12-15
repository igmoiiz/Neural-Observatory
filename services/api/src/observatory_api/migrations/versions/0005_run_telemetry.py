"""Telemetry summary of training runs.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-15
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("execution_runs") as batch:
        batch.add_column(sa.Column("telemetry", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("execution_runs") as batch:
        batch.drop_column("telemetry")
