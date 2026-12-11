from datetime import date
from decimal import Decimal
from lxml import etree


def parse_sunat_ubl_xml(xml_bytes: bytes) -> dict:
    """Extrae datos tributarios estructurados de una Factura Electrónica XML UBL 2.1 (SUNAT)."""
    root = etree.fromstring(xml_bytes)
    ns = {
        "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
        "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    }

    def _text(xpath_expr: str, default: str = "") -> str:
        res = root.xpath(xpath_expr, namespaces=ns)
        if not res:
            return default
        val = res[0].text if hasattr(res[0], "text") else str(res[0])
        return (val or default).strip()

    full_id = _text("//cbc:ID")
    parts = full_id.split("-", 1)
    serie = parts[0] if len(parts) == 2 else "F001"
    numero = parts[1] if len(parts) == 2 else full_id

    issue_date_str = _text("//cbc:IssueDate")
    fecha_emision = date.fromisoformat(issue_date_str) if issue_date_str else date.today()
    moneda = _text("//cbc:DocumentCurrencyCode", "PEN")

    ruc_emisor = _text("//cac:AccountingSupplierParty//cac:PartyIdentification/cbc:ID")
    razon_social = (
        _text("//cac:AccountingSupplierParty//cac:PartyLegalEntity/cbc:RegistrationName")
        or _text("//cac:AccountingSupplierParty//cac:PartyName/cbc:Name")
        or "PROVEEDOR XML SIN NOMBRE"
    )

    base_str = _text("//cac:TaxTotal/cac:TaxSubtotal/cbc:TaxableAmount", "0.00")
    igv_str = _text("//cac:TaxTotal/cbc:TaxAmount", "0.00")
    total_str = _text("//cac:LegalMonetaryTotal/cbc:PayableAmount", "0.00")
    descripcion = _text("//cac:InvoiceLine/cac:Item/cbc:Description", "Adquisición según comprobante XML")

    return {
        "ruc_emisor": ruc_emisor,
        "razon_social_emisor": razon_social,
        "tipo_comprobante": _text("//cbc:InvoiceTypeCode", "01"),
        "serie": serie,
        "numero": numero,
        "fecha_emision": fecha_emision,
        "moneda": moneda,
        "base_imponible": Decimal(base_str),
        "igv": Decimal(igv_str),
        "importe_total": Decimal(total_str),
        "descripcion_operacion": descripcion,
        "confianza_extraccion": 1.0,
        "texto_extraido": xml_bytes.decode("utf-8", errors="ignore")[:4000],
    }
