"""profit snapshots"""
import sqlalchemy as sa
from alembic import op

revision, down_revision = "0006", "0005"


def upgrade():
    op.create_table(
        "snapshots", sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("realized", sa.Numeric(30, 12), nullable=False),
        sa.Column("floating", sa.Numeric(30, 12), nullable=False))
    op.create_index("ix_snapshots_created_at", "snapshots", ["created_at"])


def downgrade():
    op.drop_table("snapshots")
