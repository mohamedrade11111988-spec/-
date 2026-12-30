"""portfolio id on grids"""
import sqlalchemy as sa
from alembic import op

revision, down_revision = "0004", "0003"


def upgrade():
    op.add_column("grids", sa.Column("portfolio", sa.Integer, nullable=True))


def downgrade():
    op.drop_column("grids", "portfolio")
