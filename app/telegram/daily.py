"""Send the performance report once a day; the event row survives restarts."""
from datetime import datetime

from sqlalchemy import select

from app.db.events import log
from app.db.models import Event, Grid
from app.telegram.report import report

HOUR_UTC = 6


def send_daily(db, public, now: datetime, send) -> bool:
    if now.hour < HOUR_UTC or not db.scalar(select(Grid.id).limit(1)):
        return False
    day = now.date().isoformat()
    if db.scalar(select(Event.id).where(Event.kind == "تقرير يومي", Event.detail == day)):
        return False
    text = report(db, public)
    if text.startswith("تعذر"):
        return False  # try again on the next loop
    log(db, 0, "تقرير يومي", day)
    db.commit()
    send("🗓 التقرير اليومي\n" + text[-3500:])
    return True
