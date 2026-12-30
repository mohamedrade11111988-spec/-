"""rebalance log"""
import sqlalchemy as sa
from alembic import op

revision, down_revision = "0003", "0002"


def upgrade():
    op.create_table(
        "rebalances", sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("symbol", sa.String(30), nullable=False),
        sa.Column("old_id", sa.Integer, sa.ForeignKey("grids.id"), nullable=False),
        sa.Column("new_id", sa.Integer, sa.ForeignKey("grids.id"), nullable=False),
        sa.Column("reason", sa.String(200), nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False))
    op.create_index("ix_rebalances_symbol", "rebalances", ["symbol"])


def downgrade():
    op.drop_table("rebalances")
