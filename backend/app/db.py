from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from .config import get_settings


class Base(DeclarativeBase):
    pass


url = get_settings().DATABASE_URL
engine = create_engine(
    url,
    connect_args={"check_same_thread": False} if url.startswith("sqlite") else {},
    pool_pre_ping=True,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db():
    with SessionLocal() as db:
        yield db


if url.startswith("sqlite"):
    from sqlalchemy import event

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys = ON")


def cache_owned(db, item):
    """An external ID can be refreshed only by its original owner."""
    from fastapi import HTTPException

    existing = db.get(type(item), item.id)
    if existing and existing.user_id != item.user_id:
        raise HTTPException(
            409,
            "Ce résultat fournisseur ne peut pas être réutilisé. Relancez la recherche.",
        )
    return db.merge(item)
