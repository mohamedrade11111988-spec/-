"""operation log"""
import sqlalchemy as sa
from alembic import op

revision, down_revision = "0005", "0004"


def upgrade():
    op.create_table(
        "events", sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("grid_id", sa.Integer, nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("detail", sa.String(200), nullable=False),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now(), nullable=False))
    op.create_index("ix_events_grid_id", "events", ["grid_id"])


def downgrade():
    op.drop_table("events")
