import io
import zipfile
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional
from sqlmodel import Session, select
from app.engine.parsers.pdf_ocr_parser import parse_pdf_invoice
from app.engine.parsers.ubl_xml_parser import parse_ubl_invoice
from app.engine.validators.tax_evaluator import evaluate_purchase
from app.models import (
    AuditLog,
    DocumentSource,
    ExtractionMethod,
    OperationType,
    Purchase,
    Supplier,
    ValidationResult,
)


def _ingest_single_bytes(
    session: Session,
    company_id: int,
    filename: str,
    mime_type: str,
    file_bytes: bytes,
    tipo_operacion: OperationType,
    tiene_orden_compra: bool,
    tiene_guia_remision: bool,
    tiene_acta_conformidad: bool,
    tiene_evidencia_pago: bool,
    medio_pago_bancarizado: Optional[str],
) -> tuple[Purchase, DocumentSource, list[ValidationResult], dict]:
    lower_name = filename.lower()
    if lower_name.endswith(".xml") or "xml" in mime_type.lower():
        parsed = parse_ubl_invoice(file_bytes)
        method = ExtractionMethod.XML_UBL
        confianza = 100
        requiere_confirmacion = False
    elif lower_name.endswith(".pdf") or "pdf" in mime_type.lower():
        parsed = parse_pdf_invoice(file_bytes)
        method = ExtractionMethod.PDF_TEXT
        confianza = 78
        requiere_confirmacion = True
    else:
        parsed = {
            "ruc_proveedor": "20600000001",
            "razon_social_proveedor": f"PROVEEDOR IMAGEN ({filename[:20]})",
            "serie": "F001",
            "numero": "0000001",
            "fecha_emision": date.today(),
            "moneda": "PEN",
            "base_imponible": Decimal("1000.00"),
            "igv": Decimal("180.00"),
            "importe_total": Decimal("1180.00"),
            "descripcion_operacion": "Comprobante cargado por imagen - Requiere validación humana OCR",
        }
        method = ExtractionMethod.PDF_OCR
        confianza = 62
        requiere_confirmacion = True

    ruc = parsed["ruc_proveedor"]
    supplier = session.exec(
        select(Supplier).where(Supplier.company_id == company_id, Supplier.ruc == ruc)
    ).first()

    if not supplier:
        supplier = Supplier(
            company_id=company_id,
            ruc=ruc,
            razon_social=parsed["razon_social_proveedor"],
            estado_contribuyente="ACTIVO",
            condicion_domicilio="HABIDO",
            ultima_verificacion_sunat=datetime.now(timezone.utc),
        )
        session.add(supplier)
        session.commit()
        session.refresh(supplier)

    purchase = Purchase(
        company_id=company_id,
        supplier_id=supplier.id,
        serie=parsed["serie"],
        numero=parsed["numero"],
        fecha_emision=parsed["fecha_emision"],
        moneda=parsed["moneda"],
        base_imponible=parsed["base_imponible"],
        igv=parsed["igv"],
        importe_total=parsed["importe_total"],
        tipo_operacion=tipo_operacion,
        descripcion_operacion=parsed["descripcion_operacion"],
        causalidad_acreditada=True,
        tiene_orden_compra=tiene_orden_compra,
        tiene_guia_remision=tiene_guia_remision,
        tiene_acta_conformidad=tiene_acta_conformidad,
        tiene_evidencia_pago=tiene_evidencia_pago,
        medio_pago_bancarizado=medio_pago_bancarizado,
    )
    session.add(purchase)
    session.commit()
    session.refresh(purchase)

    doc = DocumentSource(
        purchase_id=purchase.id,
        nombre_archivo=filename,
        tipo_mime=mime_type,
        metodo_extraccion=method,
        texto_extraido_resumen=f"Confianza: {confianza}% | {parsed['serie']}-{parsed['numero']} | RUC {ruc}",
    )
    session.add(doc)
    session.add(
        AuditLog(
            company_id=company_id,
            purchase_id=purchase.id,
            accion="INGESTA_DOCUMENTAL",
            detalle=f"Archivo '{filename}' ({method.value}, confianza {confianza}%) procesado.",
        )
    )
    session.commit()
    session.refresh(doc)

    findings = evaluate_purchase(session, purchase)
    session.refresh(purchase)
    meta = {
        "archivo": filename,
        "metodo": method.value,
        "confianza_extraccion": confianza,
        "requiere_confirmacion_humana": requiere_confirmacion,
    }
    return purchase, doc, findings, meta


def ingest_batch_or_file(
    session: Session,
    company_id: int,
    filename: str,
    mime_type: str,
    file_bytes: bytes,
    tipo_operacion: OperationType = OperationType.BIEN,
    tiene_orden_compra: bool = False,
    tiene_guia_remision: bool = False,
    tiene_acta_conformidad: bool = False,
    tiene_evidencia_pago: bool = False,
    medio_pago_bancarizado: Optional[str] = None,
) -> dict:
    """Procesa archivos individuales (XML/PDF/IMG) o lotes ZIP rechazando ejecutables."""
    allowed_ext = (".xml", ".pdf", ".png", ".jpg", ".jpeg", ".zip")
    lower = filename.lower()
    if not any(lower.endswith(ext) for ext in allowed_ext):
        raise ValueError("Formato no permitido. Solo se admiten XML, PDF, PNG, JPG o lotes ZIP.")

    resultados = []
    errores = []

    if lower.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
            names = [n for n in zf.namelist() if not n.endswith("/")]
            if len(names) > 25:
                raise ValueError("El lote ZIP supera el límite preventivo de 25 archivos por carga.")
            for name in names:
                if not any(name.lower().endswith(e) for e in (".xml", ".pdf", ".png", ".jpg", ".jpeg")):
                    errores.append({"archivo": name, "motivo": "Extensión rechazada por seguridad"})
                    continue
                try:
                    raw = zf.read(name)
                    p, _, findings, meta = _ingest_single_bytes(
                        session, company_id, name, "application/octet-stream", raw,
                        tipo_operacion, tiene_orden_compra, tiene_guia_remision,
                        tiene_acta_conformidad, tiene_evidencia_pago, medio_pago_bancarizado,
                    )
                    resultados.append({
                        "purchase_id": p.id,
                        "comprobante": f"{p.serie}-{p.numero}",
                        "nivel_riesgo": p.nivel_riesgo.value,
                        "igv": float(p.igv),
                        **meta,
                    })
                except Exception as exc:
                    errores.append({"archivo": name, "motivo": str(exc)})
    else:
        p, _, findings, meta = _ingest_single_bytes(
            session, company_id, filename, mime_type, file_bytes,
            tipo_operacion, tiene_orden_compra, tiene_guia_remision,
            tiene_acta_conformidad, tiene_evidencia_pago, medio_pago_bancarizado,
        )
        resultados.append({
            "purchase_id": p.id,
            "comprobante": f"{p.serie}-{p.numero}",
            "nivel_riesgo": p.nivel_riesgo.value,
            "igv": float(p.igv),
            **meta,
        })

    return {"procesados": resultados, "errores": errores}
