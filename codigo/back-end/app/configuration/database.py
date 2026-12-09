from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy.engine import Engine
from sqlmodel import Session, create_engine

from app.configuration.settings import settings


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Prepara el motor cuando una ruta futura lo solicite."""
    database_url = settings.database_url
    if not database_url:
        raise RuntimeError("Configura DATABASE_URL en .env para usar la base de datos.")
    return create_engine(database_url, pool_pre_ping=True)


def get_session() -> Iterator[Session]:
    """Dependencia de FastAPI para una futura ruta con persistencia."""
    with Session(get_engine()) as session:
        yield session
