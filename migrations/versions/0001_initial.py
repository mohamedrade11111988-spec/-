"""initial tables"""
import sqlalchemy as sa
from alembic import op

revision, down_revision = "0001", None
N = sa.Numeric(30, 12)


def col(name, type_, **kw):
    return sa.Column(name, type_, nullable=False, **kw)


def upgrade():
    op.create_table("credentials", col("id", sa.Integer, primary_key=True),
                    col("name", sa.String(40), unique=True), col("ciphertext", sa.String))
    op.create_table("grids", col("id", sa.Integer, primary_key=True),
                    col("symbol", sa.String(30)), col("mode", sa.String(10)),
                    col("status", sa.String(20)), col("capital", N), col("lower", N),
                    col("upper", N), col("created_at", sa.DateTime, server_default=sa.func.now()))
    op.create_table("orders", col("id", sa.Integer, primary_key=True),
                    col("grid_id", sa.Integer), col("client_order_id", sa.String(64), unique=True),
                    col("level", sa.Integer), col("cycle", sa.Integer), col("side", sa.String(4)),
                    col("price", N), col("qty", N), col("filled", N), col("status", sa.String(20)),
                    sa.ForeignKeyConstraint(["grid_id"], ["grids.id"]),
                    sa.UniqueConstraint("grid_id", "level", "side", "cycle"))
    for table, column in [("grids", "symbol"), ("grids", "status"),
                          ("orders", "grid_id"), ("orders", "status")]:
        op.create_index(f"ix_{table}_{column}", table, [column])


def downgrade():
    for table in ("orders", "grids", "credentials"):
        op.drop_table(table)
