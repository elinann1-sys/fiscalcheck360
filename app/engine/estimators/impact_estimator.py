from decimal import Decimal
from sqlmodel import Session, select
from app.models import Purchase, RiskLevel


def calculate_fiscal_summary(session: Session, company_id: int) -> dict:
    """Calcula los indicadores ejecutivos de protección de crédito fiscal de una empresa."""
    purchases = session.exec(
        select(Purchase).where(Purchase.company_id == company_id)
    ).all()

    total_compras = len(purchases)
    igv_total = sum((p.igv for p in purchases), Decimal("0.00"))
    igv_protegido = sum((p.igv for p in purchases if p.nivel_riesgo == RiskLevel.VERDE), Decimal("0.00"))
    igv_observado = sum((p.igv for p in purchases if p.nivel_riesgo == RiskLevel.AMARILLO), Decimal("0.00"))
    igv_alto_riesgo = sum((p.igv for p in purchases if p.nivel_riesgo == RiskLevel.ROJO), Decimal("0.00"))

    return {
        "company_id": company_id,
        "total_operaciones": total_compras,
        "conteo_semaforo": {
            "VERDE": sum(1 for p in purchases if p.nivel_riesgo == RiskLevel.VERDE),
            "AMARILLO": sum(1 for p in purchases if p.nivel_riesgo == RiskLevel.AMARILLO),
            "ROJO": sum(1 for p in purchases if p.nivel_riesgo == RiskLevel.ROJO),
            "PENDIENTE": sum(1 for p in purchases if p.nivel_riesgo == RiskLevel.PENDIENTE),
        },
        "igv_total_evaluado": float(igv_total),
        "igv_credito_protegido": float(igv_protegido),
        "igv_riesgo_moderado": float(igv_observado),
        "igv_riesgo_critico_reparo": float(igv_alto_riesgo),
        "porcentaje_proteccion": round(float(igv_protegido / igv_total * 100), 2) if igv_total > 0 else 0.0,
    }
