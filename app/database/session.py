from typing import Generator
from sqlmodel import Session
from app.database.connection import engine


def get_session() -> Generator[Session, None, None]:
    """Provee una sesión transaccional de base de datos por petición."""
    with Session(engine) as session:
        yield session
