"""settings"""
import sqlalchemy as sa
from alembic import op

revision, down_revision = "0007", "0006"


def upgrade():
    op.create_table("settings", sa.Column("key", sa.String(40), primary_key=True),
                    sa.Column("value", sa.String(40), nullable=False))


def downgrade():
    op.drop_table("settings")
