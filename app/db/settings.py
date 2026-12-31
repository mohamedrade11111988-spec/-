from app.db.models import Setting


def get(db, key: str, default: str = "") -> str:
    row = db.get(Setting, key)
    return row.value if row else default


def put(db, key: str, value: str):
    db.merge(Setting(key=key, value=value))
    db.commit()


def pop(db, key: str) -> bool:
    row = db.get(Setting, key)
    if row:
        db.delete(row)
        db.commit()
    return bool(row)


def take(db, key: str) -> str:
    value = get(db, key)
    pop(db, key)
    return value
