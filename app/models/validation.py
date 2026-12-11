from datetime import datetime, timezone
from enum import Enum
from typing import Optional
from sqlmodel import Field, SQLModel
from app.models.purchase import RiskLevel


class AlertActionStatus(str, Enum):
    PENDIENTE = "PENDIENTE"
    EN_REVISION = "EN_REVISION"
    SUBSANADO = "SUBSANADO"
    JUSTIFICADO_CONTADOR = "JUSTIFICADO_CONTADOR"


class ValidationResult(SQLModel, table=True):
    __tablename__ = "validation_results"

    id: Optional[int] = Field(default=None, primary_key=True)
    company_id: int = Field(foreign_key="companies.id", index=True)
    purchase_id: int = Field(foreign_key="purchases.id", index=True)

    rule_id: str = Field(index=True, max_length=50)
    rule_version: str = Field(max_length=20)
    nivel_riesgo: RiskLevel = Field(index=True)

    que_se_detecto: str = Field(max_length=500)
    por_que_es_importante: str = Field(max_length=600)
    informacion_sustento: str = Field(max_length=600)
    norma_criterio: str = Field(max_length=400)
    que_revisar: str = Field(max_length=600)
    origen_verificacion: str = Field(default="Motor Tributario FiscalCheck 360", max_length=150)

    estado_accion: AlertActionStatus = Field(default=AlertActionStatus.PENDIENTE)
    comentario_contador: Optional[str] = Field(default=None, max_length=600)
    fecha_verificacion: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
