from datetime import datetime, timezone
from typing import Optional
from sqlmodel import Field, SQLModel


class AuditLog(SQLModel, table=True):
    __tablename__ = "audit_logs"

    id: Optional[int] = Field(default=None, primary_key=True)
    company_id: int = Field(foreign_key="companies.id", index=True)
    user_id: Optional[int] = Field(default=None, foreign_key="users.id", index=True)

    entidad: str = Field(max_length=80)
    entidad_id: int
    accion: str = Field(max_length=100)
    detalle: str = Field(max_length=1000)
    regla_aplicada: Optional[str] = Field(default=None, max_length=50)
    version_normativa: Optional[str] = Field(default=None, max_length=20)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
