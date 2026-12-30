"""grid levels"""
import sqlalchemy as sa
from alembic import op

revision, down_revision = "0002", "0001"


def upgrade():
    op.create_table(
        "grid_levels", sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("grid_id", sa.Integer, sa.ForeignKey("grids.id"), nullable=False),
        sa.Column("level", sa.Integer, nullable=False),
        *[sa.Column(n, sa.Numeric(30, 12), nullable=False)
          for n in ("buy_price", "sell_price", "buy_qty", "sell_qty")],
        sa.UniqueConstraint("grid_id", "level"))


def downgrade():
    op.drop_table("grid_levels")
