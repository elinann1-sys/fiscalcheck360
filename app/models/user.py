from datetime import datetime, timezone
from enum import Enum
from typing import Optional
from sqlmodel import Field, SQLModel


class UserRole(str, Enum):
    ADMIN = "admin"
    CONTADOR = "contador"
    ASISTENTE = "asistente"


class User(SQLModel, table=True):
    __tablename__ = "users"

    id: Optional[int] = Field(default=None, primary_key=True)
    company_id: int = Field(foreign_key="companies.id", index=True)
    email: str = Field(index=True, unique=True, max_length=150)
    full_name: str = Field(max_length=150)
    hashed_password: str = Field(max_length=255)
    role: UserRole = Field(default=UserRole.CONTADOR)
    activo: bool = Field(default=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
