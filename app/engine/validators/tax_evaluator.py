from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from sqlmodel import Session, select
from app.engine.rules.catalog import TAX_RULES_CATALOG
from app.models import (
    AuditLog,
    Purchase,
    RiskLevel,
    Supplier,
    ValidationResult,
)


def _worst_risk(levels: list[RiskLevel]) -> RiskLevel:
    if RiskLevel.ROJO in levels:
        return RiskLevel.ROJO
    if RiskLevel.AMARILLO in levels:
        return RiskLevel.AMARILLO
    return RiskLevel.VERDE


def evaluate_purchase(
    session: Session,
    purchase: Purchase,
    user_id: Optional[int] = None,
) -> list[ValidationResult]:
    """Ejecuta el motor de control tributario preventivo sobre una operación de compra."""
    # Limpiar evaluaciones previas de esta compra para reevaluación limpia
    old_results = session.exec(
        select(ValidationResult).where(ValidationResult.purchase_id == purchase.id)
    ).all()
    for old in old_results:
        session.delete(old)

    supplier: Optional[Supplier] = None
    if purchase.supplier_id:
        supplier = session.get(Supplier, purchase.supplier_id)

    findings: list[ValidationResult] = []
    detected_levels: list[RiskLevel] = []

    # REGLA 1: Consistencia aritmética (IGV-FORM-001)
    r1 = TAX_RULES_CATALOG["IGV-FORM-001"]
    expected_igv = (purchase.base_imponible * Decimal("0.18")).quantize(Decimal("0.01"))
    expected_total = (purchase.base_imponible + purchase.igv).quantize(Decimal("0.01"))
    diff_igv = abs(purchase.igv - expected_igv)
    diff_total = abs(purchase.importe_total - expected_total)

    if diff_igv > Decimal("0.02") or diff_total > Decimal("0.02"):
        lvl = RiskLevel.ROJO
        detected_levels.append(lvl)
        findings.append(
            ValidationResult(
                company_id=purchase.company_id,
                purchase_id=purchase.id,
                rule_id=r1.rule_id,
                rule_version=r1.version,
                nivel_riesgo=lvl,
                que_se_detecto=(
                    f"Inconsistencia aritmética en comprobante {purchase.serie}-{purchase.numero}: "
                    f"IGV consignado S/ {purchase.igv} vs. esperado S/ {expected_igv}; "
                    f"Total consignado S/ {purchase.importe_total} vs. esperado S/ {expected_total}."
                ),
                por_que_es_importante=r1.por_que_es_importante,
                informacion_sustento=f"Base: {purchase.base_imponible} | IGV: {purchase.igv} | Total: {purchase.importe_total}",
                norma_criterio=r1.base_legal,
                que_revisar=r1.que_revisar,
            )
        )

    # REGLA 2: Estado y condición del proveedor (IGV-PROV-002)
    r2 = TAX_RULES_CATALOG["IGV-PROV-002"]
    if not supplier:
        lvl = RiskLevel.ROJO
        detected_levels.append(lvl)
        findings.append(
            ValidationResult(
                company_id=purchase.company_id,
                purchase_id=purchase.id,
                rule_id=r2.rule_id,
                rule_version=r2.version,
                nivel_riesgo=lvl,
                que_se_detecto="La operación no tiene un proveedor con RUC válido asociado.",
                por_que_es_importante=r2.por_que_es_importante,
                informacion_sustento="Proveedor ausente en el registro de compra.",
                norma_criterio=r2.base_legal,
                que_revisar=r2.que_revisar,
            )
        )
    else:
        estado_ok = supplier.estado_contribuyente.upper() == "ACTIVO"
        domicilio_ok = supplier.condicion_domicilio.upper() == "HABIDO"
        if not estado_ok or not domicilio_ok:
            lvl = RiskLevel.ROJO
            detected_levels.append(lvl)
            findings.append(
                ValidationResult(
                    company_id=purchase.company_id,
                    purchase_id=purchase.id,
                    rule_id=r2.rule_id,
                    rule_version=r2.version,
                    nivel_riesgo=lvl,
                    que_se_detecto=(
                        f"Proveedor {supplier.razon_social} (RUC {supplier.ruc}) presenta "
                        f"Estado: '{supplier.estado_contribuyente}' y Condición: '{supplier.condicion_domicilio}'."
                    ),
                    por_que_es_importante=r2.por_que_es_importante,
                    informacion_sustento=f"RUC: {supplier.ruc} | Estado SUNAT: {supplier.estado_contribuyente} | Domicilio: {supplier.condicion_domicilio}",
                    norma_criterio=r2.base_legal,
                    que_revisar=r2.que_revisar,
                )
            )

    # REGLA 3: Bancarización obligatoria (IGV-BANC-003)
    r3 = TAX_RULES_CATALOG["IGV-BANC-003"]
    umbral_pen = Decimal("2000.00")
    umbral_usd = Decimal("500.00")
    supera_umbral = (
        (purchase.moneda.upper() == "PEN" and purchase.importe_total >= umbral_pen)
        or (purchase.moneda.upper() == "USD" and purchase.importe_total >= umbral_usd)
    )
    if supera_umbral and (not purchase.tiene_evidencia_pago or not purchase.medio_pago_bancarizado):
        lvl = RiskLevel.ROJO
        detected_levels.append(lvl)
        findings.append(
            ValidationResult(
                company_id=purchase.company_id,
                purchase_id=purchase.id,
                rule_id=r3.rule_id,
                rule_version=r3.version,
                nivel_riesgo=lvl,
                que_se_detecto=(
                    f"Operación por {purchase.moneda} {purchase.importe_total} supera el umbral legal de bancarización "
                    "y no registra evidencia de medio de pago financiero."
                ),
                por_que_es_importante=r3.por_que_es_importante,
                informacion_sustento=f"Importe total: {purchase.moneda} {purchase.importe_total} | Evidencia pago: {purchase.tiene_evidencia_pago}",
                norma_criterio=r3.base_legal,
                que_revisar=r3.que_revisar,
            )
        )

    # REGLA 4: Fehaciencia y sustento operativo (IGV-FEHA-004)
    r4 = TAX_RULES_CATALOG["IGV-FEHA-004"]
    faltantes: list[str] = []
    if not purchase.tiene_orden_compra:
        faltantes.append("Orden de Compra / Servicio")
    if purchase.tipo_operacion.value == "BIEN" and not purchase.tiene_guia_remision:
        faltantes.append("Guía de Remisión")
    if purchase.tipo_operacion.value in ("SERVICIO", "MIXTO") and not purchase.tiene_acta_conformidad:
        faltantes.append("Acta de Conformidad / Entregable")

    if faltantes:
        lvl = RiskLevel.AMARILLO if len(faltantes) == 1 else RiskLevel.ROJO
        detected_levels.append(lvl)
        findings.append(
            ValidationResult(
                company_id=purchase.company_id,
                purchase_id=purchase.id,
                rule_id=r4.rule_id,
                rule_version=r4.version,
                nivel_riesgo=lvl,
                que_se_detecto=(
                    f"Sustento documental de fehaciencia incompleto para operación de tipo {purchase.tipo_operacion.value}. "
                    f"Falta acreditar: {', '.join(faltantes)}."
                ),
                por_que_es_importante=r4.por_que_es_importante,
                informacion_sustento=f"Tipo: {purchase.tipo_operacion.value} | Documentos faltantes: {', '.join(faltantes)}",
                norma_criterio=r4.base_legal,
                que_revisar=r4.que_revisar,
            )
        )

    # REGLA 5: Principio de causalidad (IGV-CAUS-005)
    r5 = TAX_RULES_CATALOG["IGV-CAUS-005"]
    if not purchase.causalidad_acreditada:
        lvl = RiskLevel.ROJO
        detected_levels.append(lvl)
        findings.append(
            ValidationResult(
                company_id=purchase.company_id,
                purchase_id=purchase.id,
                rule_id=r5.rule_id,
                rule_version=r5.version,
                nivel_riesgo=lvl,
                que_se_detecto="No se encuentra acreditada la relación de causalidad del gasto/costo con el giro gravado de la empresa.",
                por_que_es_importante=r5.por_que_es_importante,
                informacion_sustento=f"Descripción operación: '{purchase.descripcion_operacion}' | Causalidad marcada: False",
                norma_criterio=r5.base_legal,
                que_revisar=r5.que_revisar,
            )
        )

    # Si no hubo observaciones, emitir resultado VERDE conforme
    final_risk = _worst_risk(detected_levels)
    if not findings:
        findings.append(
            ValidationResult(
                company_id=purchase.company_id,
                purchase_id=purchase.id,
                rule_id="IGV-OK-000",
                rule_version="2026.1",
                nivel_riesgo=RiskLevel.VERDE,
                que_se_detecto="Comprobante, proveedor, bancarización y sustento de fehaciencia conformes.",
                por_que_es_importante="El crédito fiscal del IGV cuenta con respaldo preventivo sólido ante una eventual verificación de SUNAT.",
                informacion_sustento=f"Comprobante {purchase.serie}-{purchase.numero} | IGV protegido: S/ {purchase.igv}",
                norma_criterio="Arts. 18 y 19 del TUO de la Ley del IGV (D.S. N.° 055-99-EF).",
                que_revisar="Conservar expediente digital completo en archivo tributario del periodo.",
            )
        )

    purchase.nivel_riesgo = final_risk
    purchase.requiere_confirmacion_humana = final_risk in (RiskLevel.AMARILLO, RiskLevel.ROJO)
    session.add(purchase)
    for f in findings:
        session.add(f)

    audit = AuditLog(
        company_id=purchase.company_id,
        user_id=user_id,
        entidad="Purchase",
        entidad_id=purchase.id,
        accion="EVALUACION_PREVENTIVA_IGV",
        detalle=f"Evaluación completada para {purchase.serie}-{purchase.numero}. Resultado semáforo: {final_risk.value} ({len(findings)} registros).",
        regla_aplicada=",".join(f.rule_id for f in findings),
        version_normativa="2026.1",
        created_at=datetime.now(timezone.utc),
    )
    session.add(audit)
    session.commit()
    return findings
