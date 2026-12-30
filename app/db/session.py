from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import get_settings


def session() -> Session:
    url = get_settings().database_url.get_secret_value()
    url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    return Session(create_engine(url, pool_pre_ping=True))
