from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core import timing
from app.core.config import settings


def _engine_options(url: str) -> dict:
    # Serverless Postgres (e.g. Neon) suspends idle databases and drops their
    # connections: check each pooled connection before use, and recycle them
    # well before the server would close them. Not needed for SQLite (tests).
    if make_url(url).get_backend_name() == "sqlite":
        return {}
    return {"pool_pre_ping": True, "pool_recycle": 300}


engine = create_engine(settings.database_url, **_engine_options(settings.database_url))


@event.listens_for(engine, "after_cursor_execute")
def _count_statement(*_args) -> None:
    # Every statement is a round trip to the database (see the /chat log line).
    timing.count("db_queries")


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
