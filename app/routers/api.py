import csv
import io
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional
import fitz
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response, StreamingResponse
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
    return calculate_fiscal_summary(session, company_id)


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
        sire_status = (
            "ACEPTAR EN RCE" if p.nivel_riesgo.value == "VERDE"
            else "COMPLEMENTAR SUSTENTO" if p.nivel_riesgo.value == "AMARILLO"
            else "EXCLUIR (RIESGO REPARO)"
        )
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
                "accion_sire": sire_status,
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
    comentario_contador: str = Form("Expediente subsanado y verificado antes de cierre SIRE."),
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
    purchase.revisado_por_contador = True
    session.add(purchase)
    session.commit()

    findings = evaluate_purchase(session, purchase)
    for f in findings:
        f.comentario_contador = comentario_contador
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
        "Base Imponible", "IGV", "Total", "Semaforo Preventivo", "Dictamen Pre-SIRE", "Medio Pago"
    ])
    for p in purchases:
        s = session.get(Supplier, p.supplier_id) if p.supplier_id else None
        sire = "ACEPTAR" if p.nivel_riesgo.value == "VERDE" else ("COMPLEMENTAR" if p.nivel_riesgo.value == "AMARILLO" else "EXCLUIR")
        writer.writerow([
            p.id, p.fecha_emision, f"{p.serie}-{p.numero}",
            s.ruc if s else "", s.razon_social if s else "",
            s.estado_contribuyente if s else "", s.condicion_domicilio if s else "",
            p.tipo_operacion.value, p.moneda,
            p.base_imponible, p.igv, p.importe_total,
            p.nivel_riesgo.value, sire, p.medio_pago_bancarizado or "SIN SUSTENTO"
        ])
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=Papel_Trabajo_PreSIRE_FiscalCheck360.csv"},
    )


@router.get("/export/dictamen.pdf")
def export_executive_pdf(company_id: int = 1, session: Session = Depends(get_session)):
    """Genera el Dictamen Ejecutivo PDF de Auditoria Preventiva del Credito Fiscal."""
    company = session.get(Company, company_id)
    summary = calculate_fiscal_summary(session, company_id)
    purchases = session.exec(
        select(Purchase).where(Purchase.company_id == company_id).order_by(Purchase.fecha_emision)
    ).all()

    doc = fitz.open()
    page = doc.new_page(width=595, height=842)  # A4

    # Encabezado corporativo
    page.draw_rect(fitz.Rect(0, 0, 595, 85), color=(0.04, 0.12, 0.22), fill=(0.04, 0.12, 0.22))
    page.insert_text((40, 38), "FISCALCHECK 360 — DICTAMEN PREVENTIVO DE CREDITO FISCAL (IGV)", fontsize=13, color=(1, 1, 1))
    page.insert_text((40, 58), f"Contribuyente: {company.razon_social if company else 'MYPE'} | RUC: {company.ruc if company else ''}", fontsize=9, color=(0.75, 0.85, 0.95))
    page.insert_text((40, 72), f"Fecha de Emision: {datetime.now().strftime('%d/%m/%Y %H:%M')} | Normativa: TUO Ley IGV & Ley 28194 (v2026.1)", fontsize=8, color=(0.6, 0.8, 0.7))

    y = 115
    page.insert_text((40, y), "1. RESUMEN EJECUTIVO DE EXPOSICION TRIBUTARIA", fontsize=11, color=(0.05, 0.15, 0.3))
    y += 20
    metrics = [
        f"• IGV Total Evaluado en el Periodo: S/ {summary['igv_total_evaluado']:.2f} ({summary['total_operaciones']} comprobantes)",
        f"• Credito Fiscal Protegido (Conforme): S/ {summary['igv_credito_protegido']:.2f} ({summary['porcentaje_proteccion']}%)",
        f"• IGV en Riesgo Critico de Reparo SUNAT: S/ {summary['igv_riesgo_critico_reparo']:.2f}",
        f"• Multa Evitada (Art. 178 num. 1 CT + Gradualidad 95%): S/ {summary['ahorro_preventivo_gradualidad']:.2f}",
    ]
    for m in metrics:
        page.insert_text((48, y), m, fontsize=9.5, color=(0.15, 0.15, 0.15))
        y += 16

    y += 14
    page.insert_text((40, y), "2. DETALLE DE OPERACIONES EVALUADAS Y DICTAMEN PRE-SIRE", fontsize=11, color=(0.05, 0.15, 0.3))
    y += 20

    for p in purchases:
        if y > 760:
            page = doc.new_page(width=595, height=842)
            y = 50
        s = session.get(Supplier, p.supplier_id) if p.supplier_id else None
        color_tag = (0.05, 0.55, 0.3) if p.nivel_riesgo.value == "VERDE" else ((0.8, 0.5, 0.0) if p.nivel_riesgo.value == "AMARILLO" else (0.8, 0.15, 0.2))
        page.insert_text((45, y), f"[{p.nivel_riesgo.value}] {p.serie}-{p.numero} | RUC {s.ruc if s else '-'} - {s.razon_social[:38] if s else '-'}", fontsize=9, color=color_tag)
        y += 13
        page.insert_text((55, y), f"Fecha: {p.fecha_emision} | Base: S/ {p.base_imponible} | IGV: S/ {p.igv} | Total: S/ {p.importe_total}", fontsize=8.5, color=(0.25, 0.25, 0.25))
        y += 18

    y += 20
    page.insert_text((40, min(y, 790)), "Documento generado automaticamente por FiscalCheck 360 — Control Preventivo antes de anotacion en RCE (SIRE).", fontsize=8, color=(0.45, 0.45, 0.45))

    pdf_bytes = doc.tobytes()
    doc.close()
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=Dictamen_Preventivo_IGV_FiscalCheck360.pdf"},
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
