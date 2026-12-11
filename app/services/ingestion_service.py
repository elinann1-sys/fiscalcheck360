import hashlib
from pathlib import Path
from typing import Optional
from sqlmodel import Session, select
from app.core.config import settings
from app.engine.validators.tax_evaluator import evaluate_purchase
from app.integrations.ocr.pdf_extractor import extract_from_pdf
from app.integrations.sunat.ubl_parser import parse_sunat_ubl_xml
from app.models import (
    Document,
    DocumentType,
    ExtractionMethod,
    OperationType,
    Purchase,
    Supplier,
    ValidationResult,
)


def ingest_invoice_file(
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
    user_id: Optional[int] = None,
) -> tuple[Purchase, Document, list[ValidationResult]]:
    """Procesa un comprobante XML o PDF, guarda su evidencia y ejecuta el motor preventivo IGV."""
    sha256 = hashlib.sha256(file_bytes).hexdigest()
    ext = Path(filename).suffix.lower()
    safe_name = f"{company_id}_{sha256[:12]}_{Path(filename).name}"
    dest_path = settings.upload_path / safe_name
    dest_path.write_bytes(file_bytes)

    if ext == ".xml":
        parsed = parse_sunat_ubl_xml(file_bytes)
        method = ExtractionMethod.XML_STRUCTURED
        doc_type = DocumentType.COMPROBANTE_XML
        req_rev = False
    else:
        parsed = extract_from_pdf(file_bytes)
        method = ExtractionMethod.PDF_TEXT
        doc_type = DocumentType.COMPROBANTE_PDF
        req_rev = parsed.get("requiere_revision", True)

    supplier_id: Optional[int] = None
    ruc = parsed.get("ruc_emisor")
    if ruc:
        supplier = session.exec(
            select(Supplier).where(Supplier.company_id == company_id, Supplier.ruc == ruc)
        ).first()
        if not supplier:
            supplier = Supplier(
                company_id=company_id,
                ruc=ruc,
                razon_social=parsed.get("razon_social_emisor") or f"PROVEEDOR RUC {ruc}",
                estado_contribuyente="ACTIVO",
                condicion_domicilio="HABIDO",
            )
            session.add(supplier)
            session.commit()
            session.refresh(supplier)
        supplier_id = supplier.id

    purchase = Purchase(
        company_id=company_id,
        supplier_id=supplier_id,
        tipo_comprobante=parsed.get("tipo_comprobante", "01"),
        serie=parsed.get("serie") or "F001",
        numero=parsed.get("numero") or "000001",
        fecha_emision=parsed["fecha_emision"],
        moneda=parsed.get("moneda", "PEN"),
        base_imponible=parsed["base_imponible"],
        igv=parsed["igv"],
        importe_total=parsed["importe_total"],
        tipo_operacion=tipo_operacion,
        descripcion_operacion=parsed.get("descripcion_operacion") or f"Comprobante {filename}",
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

    document = Document(
        company_id=company_id,
        purchase_id=purchase.id,
        nombre_archivo=filename,
        extension=ext,
        mime_type=mime_type,
        tamano_bytes=len(file_bytes),
        sha256_hash=sha256,
        ruta_almacenamiento=str(dest_path),
        tipo_documento=doc_type,
        metodo_extraccion=method,
        confianza_extraccion=parsed.get("confianza_extraccion", 1.0),
        requiere_revision_extraccion=req_rev,
        texto_extraido=parsed.get("texto_extraido"),
    )
    session.add(document)
    session.commit()
    session.refresh(document)

    findings = evaluate_purchase(session, purchase, user_id=user_id)
    session.refresh(purchase)
    return purchase, document, findings
