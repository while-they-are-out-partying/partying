"""SQLAlchemy engine, session factory, and declarative base for MySQL."""

from datetime import datetime, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import get_settings


def utcnow() -> datetime:
    """Return current UTC timestamp as naive datetime (compatible with MySQL DATETIME)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


settings = get_settings()

engine_kwargs = {
    "pool_pre_ping": True,
}
if settings.DATABASE_URL.startswith("mysql"):
    engine_kwargs.update(
        {
            "pool_recycle": 1800,
            "pool_size": 10,
            "max_overflow": 20,
        }
    )

engine = create_engine(settings.DATABASE_URL, **engine_kwargs)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    """FastAPI dependency yielding a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
