from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlmodel import Session, select
from app.database.session import get_session
from app.engine.estimators.impact_estimator import calculate_fiscal_summary
from app.engine.validators.tax_evaluator import evaluate_purchase
from app.models import (
    AlertActionStatus,
    AuditLog,
    OperationType,
    Purchase,
    Supplier,
    ValidationResult,
)
from app.services.ingestion_service import ingest_invoice_file

router = APIRouter(prefix="/api", tags=["Control Tributario Preventivo"])


@router.get("/summary")
def get_company_summary(company_id: int = 1, session: Session = Depends(get_session)) -> dict:
    return calculate_fiscal_summary(session, company_id)


@router.get("/purchases")
def list_purchases(company_id: int = 1, session: Session = Depends(get_session)) -> list[dict]:
    purchases = session.exec(
        select(Purchase).where(Purchase.company_id == company_id).order_by(Purchase.id.desc())
    ).all()
    output = []
    for p in purchases:
        supplier = session.get(Supplier, p.supplier_id) if p.supplier_id else None
        alerts = session.exec(
            select(ValidationResult).where(ValidationResult.purchase_id == p.id)
        ).all()
        output.append(
            {
                "id": p.id,
                "comprobante": f"{p.serie}-{p.numero}",
                "fecha_emision": str(p.fecha_emision),
                "moneda": p.moneda,
                "base_imponible": float(p.base_imponible),
                "igv": float(p.igv),
                "importe_total": float(p.importe_total),
                "tipo_operacion": p.tipo_operacion.value,
                "descripcion_operacion": p.descripcion_operacion,
                "nivel_riesgo": p.nivel_riesgo.value,
                "proveedor": {
                    "ruc": supplier.ruc if supplier else "SIN RUC",
                    "razon_social": supplier.razon_social if supplier else "No registrado",
                    "estado": supplier.estado_contribuyente if supplier else "-",
                    "condicion": supplier.condicion_domicilio if supplier else "-",
                },
                "alertas": [
                    {
                        "id": a.id,
                        "rule_id": a.rule_id,
                        "rule_version": a.rule_version,
                        "nivel_riesgo": a.nivel_riesgo.value,
                        "que_se_detecto": a.que_se_detecto,
                        "por_que_es_importante": a.por_que_es_importante,
                        "informacion_sustento": a.informacion_sustento,
                        "norma_criterio": a.norma_criterio,
                        "que_revisar": a.que_revisar,
                        "origen_verificacion": a.origen_verificacion,
                        "estado_accion": a.estado_accion.value,
                    }
                    for a in alerts
                ],
            }
        )
    return output


@router.post("/purchases/upload")
async def upload_and_evaluate(
    file: UploadFile = File(...),
    company_id: int = Form(1),
    tipo_operacion: OperationType = Form(OperationType.BIEN),
    tiene_orden_compra: bool = Form(False),
    tiene_guia_remision: bool = Form(False),
    tiene_acta_conformidad: bool = Form(False),
    tiene_evidencia_pago: bool = Form(False),
    medio_pago_bancarizado: Optional[str] = Form(None),
    session: Session = Depends(get_session),
) -> dict:
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="El archivo enviado está vacío.")

    purchase, doc, findings = ingest_invoice_file(
        session=session,
        company_id=company_id,
        filename=file.filename or "comprobante.xml",
        mime_type=file.content_type or "application/octet-stream",
        file_bytes=content,
        tipo_operacion=tipo_operacion,
        tiene_orden_compra=tiene_orden_compra,
        tiene_guia_remision=tiene_guia_remision,
        tiene_acta_conformidad=tiene_acta_conformidad,
        tiene_evidencia_pago=tiene_evidencia_pago,
        medio_pago_bancarizado=medio_pago_bancarizado or None,
    )
    return {
        "purchase_id": purchase.id,
        "comprobante": f"{purchase.serie}-{purchase.numero}",
        "nivel_riesgo": purchase.nivel_riesgo.value,
        "igv": float(purchase.igv),
        "metodo_extraccion": doc.metodo_extraccion.value,
        "confianza_extraccion": doc.confianza_extraccion,
        "alertas_generadas": len(findings),
    }


@router.post("/purchases/{purchase_id}/remediate")
def remediate_purchase_support(
    purchase_id: int,
    tiene_orden_compra: bool = Form(True),
    tiene_guia_remision: bool = Form(True),
    tiene_acta_conformidad: bool = Form(True),
    tiene_evidencia_pago: bool = Form(True),
    medio_pago_bancarizado: str = Form("Transferencia Bancaria Subsanada"),
    session: Session = Depends(get_session),
) -> dict:
    """Permite subsanar evidencias documentales antes del cierre y reevaluar el semáforo."""
    purchase = session.get(Purchase, purchase_id)
    if not purchase:
        raise HTTPException(status_code=404, detail="Compra no encontrada.")

    purchase.tiene_orden_compra = tiene_orden_compra
    purchase.tiene_guia_remision = tiene_guia_remision
    purchase.tiene_acta_conformidad = tiene_acta_conformidad
    purchase.tiene_evidencia_pago = tiene_evidencia_pago
    purchase.medio_pago_bancarizado = medio_pago_bancarizado
    session.add(purchase)
    session.commit()

    findings = evaluate_purchase(session, purchase)
    for f in findings:
        if f.rule_id == "IGV-OK-000":
            f.estado_accion = AlertActionStatus.SUBSANADO
            session.add(f)
    session.commit()
    session.refresh(purchase)

    return {
        "purchase_id": purchase.id,
        "nuevo_nivel_riesgo": purchase.nivel_riesgo.value,
        "total_hallazgos": len(findings),
    }


@router.get("/audit-logs")
def list_audit_logs(company_id: int = 1, session: Session = Depends(get_session)) -> list[AuditLog]:
    return list(
        session.exec(
            select(AuditLog)
            .where(AuditLog.company_id == company_id)
            .order_by(AuditLog.id.desc())
            .limit(25)
        ).all()
    )
