from datetime import datetime, timezone
from typing import Optional
from sqlmodel import Field, SQLModel


class Company(SQLModel, table=True):
    __tablename__ = "companies"

    id: Optional[int] = Field(default=None, primary_key=True)
    ruc: str = Field(index=True, unique=True, min_length=11, max_length=11)
    razon_social: str = Field(max_length=200)
    nombre_comercial: Optional[str] = Field(default=None, max_length=200)
    regimen_tributario: str = Field(default="MYPE Tributario", max_length=80)
    departamento: str = Field(default="La Libertad", max_length=80)
    provincia: str = Field(default="Trujillo", max_length=80)
    activo: bool = Field(default=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
