from datetime import datetime, timezone
from typing import Optional
from sqlmodel import Field, SQLModel


class Supplier(SQLModel, table=True):
    __tablename__ = "suppliers"

    id: Optional[int] = Field(default=None, primary_key=True)
    company_id: int = Field(foreign_key="companies.id", index=True)
    ruc: str = Field(index=True, min_length=11, max_length=11)
    razon_social: str = Field(max_length=200)
    estado_contribuyente: str = Field(default="ACTIVO", max_length=50)
    condicion_domicilio: str = Field(default="HABIDO", max_length=50)
    actividad_economica: Optional[str] = Field(default=None, max_length=250)
    es_agente_retencion: bool = Field(default=False)
    es_buen_contribuyente: bool = Field(default=False)
    ultima_verificacion_sunat: Optional[datetime] = Field(default=None)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
