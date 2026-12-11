from decimal import Decimal
from sqlmodel import Session, select
from app.models import Purchase, RiskLevel, ValidationResult


def calculate_fiscal_summary(session: Session, company_id: int) -> dict:
    """Calcula indicadores ejecutivos, exposicion IGV, multa Art. 178-1 y ahorro preventivo."""
    purchases = session.exec(
        select(Purchase).where(Purchase.company_id == company_id)
    ).all()

    total_compras = len(purchases)
    igv_total = sum((p.igv for p in purchases), Decimal("0.00"))
    igv_protegido = sum((p.igv for p in purchases if p.nivel_riesgo == RiskLevel.VERDE), Decimal("0.00"))
    igv_observado = sum((p.igv for p in purchases if p.nivel_riesgo == RiskLevel.AMARILLO), Decimal("0.00"))
    igv_alto_riesgo = sum((p.igv for p in purchases if p.nivel_riesgo == RiskLevel.ROJO), Decimal("0.00"))

    # Calculo tributario: Multa Art. 178 num. 1 CT = 50% del tributo omitido
    # Con subsanacion voluntaria (Gradualidad 95%), el contribuyente evita el 95% de la multa
    multa_potencial_sunat = (igv_alto_riesgo * Decimal("0.50")).quantize(Decimal("0.01"))
    ahorro_gradualidad = (multa_potencial_sunat * Decimal("0.95")).quantize(Decimal("0.01"))

    alerts = session.exec(
        select(ValidationResult).where(ValidationResult.company_id == company_id)
    ).all()
    by_rule: dict[str, int] = {}
    for a in alerts:
        if a.rule_id != "IGV-OK-000":
            by_rule[a.rule_id] = by_rule.get(a.rule_id, 0) + 1

    # Clasificacion Pre-SIRE (RCE SUNAT)
    sire_aceptar = sum(1 for p in purchases if p.nivel_riesgo == RiskLevel.VERDE)
    sire_complementar = sum(1 for p in purchases if p.nivel_riesgo == RiskLevel.AMARILLO)
    sire_excluir = sum(1 for p in purchases if p.nivel_riesgo == RiskLevel.ROJO)

    return {
        "company_id": company_id,
        "total_operaciones": total_compras,
        "conteo_semaforo": {
            "VERDE": sire_aceptar,
            "AMARILLO": sire_complementar,
            "ROJO": sire_excluir,
            "PENDIENTE": sum(1 for p in purchases if p.nivel_riesgo == RiskLevel.PENDIENTE),
        },
        "igv_total_evaluado": float(igv_total),
        "igv_credito_protegido": float(igv_protegido),
        "igv_riesgo_moderado": float(igv_observado),
        "igv_riesgo_critico_reparo": float(igv_alto_riesgo),
        "multa_art_178_potencial": float(multa_potencial_sunat),
        "ahorro_preventivo_gradualidad": float(ahorro_gradualidad),
        "porcentaje_proteccion": round(float(igv_protegido / igv_total * 100), 1) if igv_total > 0 else 0.0,
        "hallazgos_por_regla": by_rule,
        "pre_sire": {
            "listos_aceptar": sire_aceptar,
            "requieren_complementar": sire_complementar,
            "excluir_reparo": sire_excluir,
        },
    }
