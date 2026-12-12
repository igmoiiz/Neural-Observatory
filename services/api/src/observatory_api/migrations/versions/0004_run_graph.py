"""Link an inspection run to the graph it produced.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-12
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

FK = "fk_execution_runs_graph"


def upgrade() -> None:
    with op.batch_alter_table("execution_runs") as batch:
        batch.add_column(sa.Column("graph_record_id", sa.String(36), nullable=True))
        batch.create_foreign_key(
            FK, "architecture_graphs", ["graph_record_id"], ["id"], ondelete="SET NULL"
        )


def downgrade() -> None:
    with op.batch_alter_table("execution_runs") as batch:
        batch.drop_constraint(FK, type_="foreignkey")
        batch.drop_column("graph_record_id")
