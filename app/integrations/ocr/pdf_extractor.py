import re
from datetime import date
from decimal import Decimal
import fitz


def extract_from_pdf(pdf_bytes: bytes) -> dict:
    """Extrae texto y campos clave desde un comprobante o sustento en formato PDF."""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    full_text = "\n".join(page.get_text("text") for page in doc).strip()
    doc.close()

    if len(full_text) < 30:
        return {
            "texto_extraido": full_text,
            "confianza_extraccion": 0.35,
            "requiere_revision": True,
            "ruc_emisor": None,
            "serie": None,
            "numero": None,
            "fecha_emision": date.today(),
            "base_imponible": Decimal("0.00"),
            "igv": Decimal("0.00"),
            "importe_total": Decimal("0.00"),
        }

    ruc_match = re.search(r"\b(10|20)\d{9}\b", full_text)
    comp_match = re.search(r"\b([FEBP][A-Z0-9]{3})-(\d{1,8})\b", full_text)
    total_match = re.search(r"(?:TOTAL|IMPORTE TOTAL)\s*:?\s*(?:S/|PEN|USD)?\s*([\d,]+\.\d{2})", full_text, re.I)

    total = Decimal(total_match.group(1).replace(",", "")) if total_match else Decimal("0.00")
    base = (total / Decimal("1.18")).quantize(Decimal("0.01")) if total > 0 else Decimal("0.00")
    igv = (total - base).quantize(Decimal("0.01")) if total > 0 else Decimal("0.00")

    return {
        "texto_extraido": full_text[:4000],
        "confianza_extraccion": 0.85 if (ruc_match and comp_match and total > 0) else 0.55,
        "requiere_revision": not (ruc_match and comp_match and total > 0),
        "ruc_emisor": ruc_match.group(0) if ruc_match else None,
        "serie": comp_match.group(1) if comp_match else "F001",
        "numero": comp_match.group(2) if comp_match else "000000",
        "fecha_emision": date.today(),
        "base_imponible": base,
        "igv": igv,
        "importe_total": total,
    }
