from datetime import date, datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Optional
from sqlmodel import Field, SQLModel


class OperationType(str, Enum):
    BIEN = "BIEN"
    SERVICIO = "SERVICIO"
    MIXTO = "MIXTO"


class RiskLevel(str, Enum):
    VERDE = "VERDE"
    AMARILLO = "AMARILLO"
    ROJO = "ROJO"
    PENDIENTE = "PENDIENTE"


class Purchase(SQLModel, table=True):
    __tablename__ = "purchases"

    id: Optional[int] = Field(default=None, primary_key=True)
    company_id: int = Field(foreign_key="companies.id", index=True)
    supplier_id: Optional[int] = Field(default=None, foreign_key="suppliers.id", index=True)

    tipo_comprobante: str = Field(default="01", max_length=10)
    serie: str = Field(max_length=10)
    numero: str = Field(max_length=20)
    fecha_emision: date
    moneda: str = Field(default="PEN", max_length=5)
    tipo_cambio: Decimal = Field(default=Decimal("1.0000"), max_digits=10, decimal_places=4)

    base_imponible: Decimal = Field(default=Decimal("0.00"), max_digits=14, decimal_places=2)
    igv: Decimal = Field(default=Decimal("0.00"), max_digits=14, decimal_places=2)
    importe_total: Decimal = Field(default=Decimal("0.00"), max_digits=14, decimal_places=2)

    tipo_operacion: OperationType = Field(default=OperationType.BIEN)
    descripcion_operacion: str = Field(max_length=500)
    causalidad_acreditada: bool = Field(default=True)
    tiene_orden_compra: bool = Field(default=False)
    tiene_guia_remision: bool = Field(default=False)
    tiene_acta_conformidad: bool = Field(default=False)
    tiene_evidencia_pago: bool = Field(default=False)
    medio_pago_bancarizado: Optional[str] = Field(default=None, max_length=80)

    nivel_riesgo: RiskLevel = Field(default=RiskLevel.PENDIENTE, index=True)
    requiere_confirmacion_humana: bool = Field(default=False)
    revisado_por_contador: bool = Field(default=False)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
