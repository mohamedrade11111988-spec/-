from sqlalchemy import select

from app.db.models import Event


def log(db, grid_id: int, kind: str, detail: str = ""):
    """Added to the current transaction, so it is saved together with the change."""
    db.add(Event(grid_id=grid_id, kind=kind, detail=detail[:200]))


def recent(db, limit=15) -> list[str]:
    rows = db.scalars(select(Event).order_by(Event.id.desc()).limit(limit))
    return [f"{e.created_at:%m-%d %H:%M} UTC | #{e.grid_id} | {e.kind} {e.detail}" for e in rows]
