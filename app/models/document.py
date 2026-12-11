from datetime import datetime, timezone
from enum import Enum
from typing import Optional
from sqlmodel import Field, SQLModel


class DocumentType(str, Enum):
    COMPROBANTE_XML = "COMPROBANTE_XML"
    COMPROBANTE_PDF = "COMPROBANTE_PDF"
    ORDEN_COMPRA = "ORDEN_COMPRA"
    GUIA_REMISION = "GUIA_REMISION"
    ACTA_CONFORMIDAD = "ACTA_CONFORMIDAD"
    VOUCHER_PAGO = "VOUCHER_PAGO"
    OTRO_SUSTENTO = "OTRO_SUSTENTO"


class ExtractionMethod(str, Enum):
    XML_STRUCTURED = "XML_STRUCTURED"
    PDF_TEXT = "PDF_TEXT"
    OCR_TESSERACT = "OCR_TESSERACT"
    MANUAL = "MANUAL"


class Document(SQLModel, table=True):
    __tablename__ = "documents"

    id: Optional[int] = Field(default=None, primary_key=True)
    company_id: int = Field(foreign_key="companies.id", index=True)
    purchase_id: Optional[int] = Field(default=None, foreign_key="purchases.id", index=True)

    nombre_archivo: str = Field(max_length=255)
    extension: str = Field(max_length=15)
    mime_type: str = Field(max_length=100)
    tamano_bytes: int
    sha256_hash: str = Field(index=True, max_length=64)
    ruta_almacenamiento: str = Field(max_length=500)

    tipo_documento: DocumentType = Field(default=DocumentType.COMPROBANTE_PDF)
    metodo_extraccion: ExtractionMethod = Field(default=ExtractionMethod.PDF_TEXT)
    confianza_extraccion: float = Field(default=1.0)
    requiere_revision_extraccion: bool = Field(default=False)
    texto_extraido: Optional[str] = Field(default=None)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
