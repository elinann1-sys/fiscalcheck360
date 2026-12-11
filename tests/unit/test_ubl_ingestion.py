from sqlmodel import Session, SQLModel, create_engine
from app.models import Company, OperationType, RiskLevel
from app.services.ingestion_service import ingest_invoice_file

SAMPLE_UBL_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
         xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
         xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
    <cbc:ID>F001-0000999</cbc:ID>
    <cbc:IssueDate>2026-12-08</cbc:IssueDate>
    <cbc:InvoiceTypeCode>01</cbc:InvoiceTypeCode>
    <cbc:DocumentCurrencyCode>PEN</cbc:DocumentCurrencyCode>
    <cac:AccountingSupplierParty>
        <cac:Party>
            <cac:PartyIdentification>
                <cbc:ID>20555666777</cbc:ID>
            </cac:PartyIdentification>
            <cac:PartyLegalEntity>
                <cbc:RegistrationName>ALGODONES DEL NORTE S.A.C.</cbc:RegistrationName>
            </cac:PartyLegalEntity>
        </cac:Party>
    </cac:AccountingSupplierParty>
    <cac:TaxTotal>
        <cbc:TaxAmount currencyID="PEN">540.00</cbc:TaxAmount>
        <cac:TaxSubtotal>
            <cbc:TaxableAmount currencyID="PEN">3000.00</cbc:TaxableAmount>
            <cbc:TaxAmount currencyID="PEN">540.00</cbc:TaxAmount>
        </cac:TaxSubtotal>
    </cac:TaxTotal>
    <cac:LegalMonetaryTotal>
        <cbc:PayableAmount currencyID="PEN">3540.00</cbc:PayableAmount>
    </cac:LegalMonetaryTotal>
    <cac:InvoiceLine>
        <cac:Item>
            <cbc:Description>Tela jersey 100% algodon pima</cbc:Description>
        </cac:Item>
    </cac:InvoiceLine>
</Invoice>"""


def test_xml_ubl_ingestion_and_evaluation() -> None:
    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)

    with Session(engine) as session:
        c = Company(ruc="20601234567", razon_social="MYPE TRUJILLO S.A.C.")
        session.add(c)
        session.commit()
        session.refresh(c)

        purchase, doc, findings = ingest_invoice_file(
            session=session,
            company_id=c.id,
            filename="20555666777-01-F001-0000999.xml",
            mime_type="application/xml",
            file_bytes=SAMPLE_UBL_XML,
            tipo_operacion=OperationType.BIEN,
            tiene_orden_compra=True,
            tiene_guia_remision=True,
            tiene_evidencia_pago=True,
            medio_pago_bancarizado="Transferencia Interbank",
        )

        assert purchase.serie == "F001"
        assert purchase.numero == "0000999"
        assert float(purchase.igv) == 540.00
        assert purchase.nivel_riesgo == RiskLevel.VERDE
        assert doc.confianza_extraccion == 1.0
        assert len(findings) == 1
