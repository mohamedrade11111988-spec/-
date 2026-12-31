from datetime import datetime
from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NUM = Numeric(30, 12)


class Base(DeclarativeBase):
    pass


class Credential(Base):
    __tablename__ = "credentials"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(40), unique=True)
    ciphertext: Mapped[str]


class Grid(Base):
    __tablename__ = "grids"
    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(30), index=True)
    mode: Mapped[str] = mapped_column(String(10), default="paper")
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    capital: Mapped[Decimal] = mapped_column(NUM)
    lower: Mapped[Decimal] = mapped_column(NUM)
    upper: Mapped[Decimal] = mapped_column(NUM)
    portfolio: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (UniqueConstraint("grid_id", "level", "side", "cycle"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    grid_id: Mapped[int] = mapped_column(ForeignKey("grids.id"), index=True)
    client_order_id: Mapped[str] = mapped_column(String(64), unique=True)
    level: Mapped[int]
    cycle: Mapped[int]
    side: Mapped[str] = mapped_column(String(4))
    price: Mapped[Decimal] = mapped_column(NUM)
    qty: Mapped[Decimal] = mapped_column(NUM)
    filled: Mapped[Decimal] = mapped_column(NUM, default=0)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)


class GridLevel(Base):
    __tablename__ = "grid_levels"
    __table_args__ = (UniqueConstraint("grid_id", "level"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    grid_id: Mapped[int] = mapped_column(ForeignKey("grids.id"))
    level: Mapped[int]
    buy_price: Mapped[Decimal] = mapped_column(NUM)
    sell_price: Mapped[Decimal] = mapped_column(NUM)
    buy_qty: Mapped[Decimal] = mapped_column(NUM)
    sell_qty: Mapped[Decimal] = mapped_column(NUM)


class Rebalance(Base):
    __tablename__ = "rebalances"
    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(30), index=True)
    old_id: Mapped[int] = mapped_column(ForeignKey("grids.id"))
    new_id: Mapped[int] = mapped_column(ForeignKey("grids.id"))
    reason: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime]


class Event(Base):
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True)
    grid_id: Mapped[int] = mapped_column(index=True)
    kind: Mapped[str] = mapped_column(String(20))
    detail: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Snapshot(Base):
    __tablename__ = "snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(index=True)
    realized: Mapped[Decimal] = mapped_column(NUM)
    floating: Mapped[Decimal] = mapped_column(NUM)


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[str] = mapped_column(String(40))
