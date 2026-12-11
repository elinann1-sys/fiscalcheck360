from sqlmodel import SQLModel, create_engine
from app.core.config import settings

connect_args = {"check_same_thread": False} if settings.DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,
    connect_args=connect_args,
)


def create_db_and_tables() -> None:
    """Crea todas las tablas registradas en SQLModel."""
    SQLModel.metadata.create_all(engine)
