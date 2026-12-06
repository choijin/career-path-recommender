"""Small, shared PostgreSQL connection helpers."""

from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker


def create_database_engine(database_url: str) -> Engine:
    """Create a bounded connection pool using the project's PostgreSQL driver."""
    connection_url = make_url(database_url)
    if connection_url.drivername == "postgresql":
        connection_url = connection_url.set(drivername="postgresql+psycopg")
    if connection_url.drivername != "postgresql+psycopg":
        raise ValueError("DATABASE_URL must use PostgreSQL with the psycopg driver")

    return create_engine(
        connection_url,
        pool_size=2,
        max_overflow=0,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 5, "options": "-c timezone=UTC"},
    )


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Return sessions whose loaded values remain readable after a commit."""
    return sessionmaker(bind=engine, expire_on_commit=False)
