import csv
import io
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from sqlmodel import Session, select
from app.database.session import get_session
from app.engine.estimators.impact_estimator import calculate_fiscal_summary
from app.engine.validators.tax_evaluator import evaluate_purchase
from app.models import (
    AlertActionStatus,
    AuditLog,
    Company,
    OperationType,
    Purchase,
    Supplier,
    ValidationResult,
)
from app.services.ingestion_service import ingest_invoice_file

router = APIRouter(prefix="/api", tags=["Suite FiscalCheck 360"])


@router.get("/companies")
def list_companies(session: Session = Depends(get_session)) -> list[Company]:
    return list(session.exec(select(Company)).all())


@router.get("/summary")
def get_company_summary(company_id: int = 1, session: Session = Depends(get_session)) -> dict:
    base = calculate_fiscal_summary(session, company_id)
    alerts = session.exec(
        select(ValidationResult).where(ValidationResult.company_id == company_id)
    ).all()
    by_rule: dict[str, int] = {}
    for a in alerts:
        if a.rule_id != "IGV-OK-000":
            by_rule[a.rule_id] = by_rule.get(a.rule_id, 0) + 1
    base["hallazgos_por_regla"] = by_rule
    return base


@router.get("/suppliers")
def list_suppliers(company_id: int = 1, session: Session = Depends(get_session)) -> list[Supplier]:
    return list(
        session.exec(select(Supplier).where(Supplier.company_id == company_id)).all()
    )


@router.post("/suppliers/{supplier_id}/status")
def update_supplier_status(
    supplier_id: int,
    estado_contribuyente: str = Form(...),
    condicion_domicilio: str = Form(...),
    session: Session = Depends(get_session),
) -> dict:
    supplier = session.get(Supplier, supplier_id)
    if not supplier:
        raise HTTPException(status_code=404, detail="Proveedor no encontrado")
    supplier.estado_contribuyente = estado_contribuyente.upper()
    supplier.condicion_domicilio = condicion_domicilio.upper()
    supplier.ultima_verificacion_sunat = datetime.now(timezone.utc)
    session.add(supplier)
    session.commit()

    # Reevaluar compras vinculadas a este proveedor
    purchases = session.exec(
        select(Purchase).where(Purchase.supplier_id == supplier.id)
    ).all()
    for p in purchases:
        evaluate_purchase(session, p)

    return {"status": "updated", "compras_reevaluadas": len(purchases)}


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
                "sustentos": {
                    "orden_compra": p.tiene_orden_compra,
                    "guia_remision": p.tiene_guia_remision,
                    "acta_conformidad": p.tiene_acta_conformidad,
                    "evidencia_pago": p.tiene_evidencia_pago,
                    "medio_pago": p.medio_pago_bancarizado or "No acreditado",
                },
                "proveedor": {
                    "id": supplier.id if supplier else None,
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
                        "estado_accion": a.estado_accion.value,
                    }
                    for a in alerts
                ],
            }
        )
    return output


@router.post("/purchases/manual")
def create_manual_purchase(
    company_id: int = Form(1),
    ruc_proveedor: str = Form(...),
    razon_social_proveedor: str = Form(...),
    estado_proveedor: str = Form("ACTIVO"),
    condicion_proveedor: str = Form("HABIDO"),
    serie: str = Form(...),
    numero: str = Form(...),
    fecha_emision: date = Form(...),
    moneda: str = Form("PEN"),
    base_imponible: Decimal = Form(...),
    igv: Decimal = Form(...),
    importe_total: Decimal = Form(...),
    tipo_operacion: OperationType = Form(OperationType.BIEN),
    descripcion_operacion: str = Form(...),
    tiene_orden_compra: bool = Form(False),
    tiene_guia_remision: bool = Form(False),
    tiene_acta_conformidad: bool = Form(False),
    tiene_evidencia_pago: bool = Form(False),
    medio_pago_bancarizado: Optional[str] = Form(None),
    session: Session = Depends(get_session),
) -> dict:
    supplier = session.exec(
        select(Supplier).where(Supplier.company_id == company_id, Supplier.ruc == ruc_proveedor)
    ).first()
    if not supplier:
        supplier = Supplier(
            company_id=company_id,
            ruc=ruc_proveedor,
            razon_social=razon_social_proveedor,
            estado_contribuyente=estado_proveedor.upper(),
            condicion_domicilio=condicion_proveedor.upper(),
            ultima_verificacion_sunat=datetime.now(timezone.utc),
        )
        session.add(supplier)
        session.commit()
        session.refresh(supplier)

    purchase = Purchase(
        company_id=company_id,
        supplier_id=supplier.id,
        serie=serie.upper(),
        numero=numero,
        fecha_emision=fecha_emision,
        moneda=moneda.upper(),
        base_imponible=base_imponible,
        igv=igv,
        importe_total=importe_total,
        tipo_operacion=tipo_operacion,
        descripcion_operacion=descripcion_operacion,
        causalidad_acreditada=True,
        tiene_orden_compra=tiene_orden_compra,
        tiene_guia_remision=tiene_guia_remision,
        tiene_acta_conformidad=tiene_acta_conformidad,
        tiene_evidencia_pago=tiene_evidencia_pago,
        medio_pago_bancarizado=medio_pago_bancarizado or None,
    )
    session.add(purchase)
    session.commit()
    session.refresh(purchase)
    evaluate_purchase(session, purchase)
    session.refresh(purchase)
    return {"purchase_id": purchase.id, "nivel_riesgo": purchase.nivel_riesgo.value}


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

    return {"purchase_id": purchase.id, "nuevo_nivel_riesgo": purchase.nivel_riesgo.value}


@router.get("/export/report.csv")
def export_preventive_report(company_id: int = 1, session: Session = Depends(get_session)):
    purchases = session.exec(
        select(Purchase).where(Purchase.company_id == company_id).order_by(Purchase.fecha_emision)
    ).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "ID", "Fecha Emision", "Comprobante", "RUC Proveedor", "Razon Social",
        "Estado SUNAT", "Domicilio", "Tipo Operacion", "Moneda",
        "Base Imponible", "IGV", "Total", "Semaforo Preventivo", "Medio Pago"
    ])
    for p in purchases:
        s = session.get(Supplier, p.supplier_id) if p.supplier_id else None
        writer.writerow([
            p.id, p.fecha_emision, f"{p.serie}-{p.numero}",
            s.ruc if s else "", s.razon_social if s else "",
            s.estado_contribuyente if s else "", s.condicion_domicilio if s else "",
            p.tipo_operacion.value, p.moneda,
            p.base_imponible, p.igv, p.importe_total,
            p.nivel_riesgo.value, p.medio_pago_bancarizado or "SIN SUSTENTO"
        ])
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=Papel_Trabajo_Preventivo_IGV_FiscalCheck360.csv"},
    )


@router.get("/audit-logs")
def list_audit_logs(company_id: int = 1, session: Session = Depends(get_session)) -> list[AuditLog]:
    return list(
        session.exec(
            select(AuditLog)
            .where(AuditLog.company_id == company_id)
            .order_by(AuditLog.id.desc())
            .limit(40)
        ).all()
    )
