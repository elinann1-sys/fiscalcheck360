from dataclasses import dataclass


@dataclass(frozen=True)
class TaxRuleDefinition:
    rule_id: str
    version: str
    nombre: str
    base_legal: str
    por_que_es_importante: str
    que_revisar: str


TAX_RULES_CATALOG: dict[str, TaxRuleDefinition] = {
    "IGV-FORM-001": TaxRuleDefinition(
        rule_id="IGV-FORM-001",
        version="2026.1",
        nombre="Consistencia aritmética de Base Imponible, IGV (18%) y Total",
        base_legal="Art. 19 inc. a) del TUO de la Ley del IGV (D.S. N.° 055-99-EF) — Discriminación correcta del impuesto.",
        por_que_es_importante="Un error en el cálculo del IGV o en la suma total invalida el registro contable del crédito fiscal y genera inconsistencias en el RVIE/RCE (SIRE SUNAT).",
        que_revisar="Verificar el XML UBL 2.1 del comprobante emitido y solicitar nota de crédito o reemplazo del comprobante si el impuesto está mal calculado.",
    ),
    "IGV-PROV-002": TaxRuleDefinition(
        rule_id="IGV-PROV-002",
        version="2026.1",
        nombre="Estado Activo y Condición de Domicilio Habido del Proveedor",
        base_legal="Art. 19 inc. b) del TUO de la Ley del IGV y D. Leg. N.° 980 — Requisitos formales del emisor.",
        por_que_es_importante="Los comprobantes emitidos por proveedores con Baja de Oficio, Suspendidos o con condición No Habido a la fecha de emisión no otorgan derecho al crédito fiscal del IGV.",
        que_revisar="Consultar la Ficha RUC histórica en SUNAT a la fecha de emisión del comprobante y verificar si el proveedor levantó la condición de No Habido antes del cierre del periodo.",
    ),
    "IGV-BANC-003": TaxRuleDefinition(
        rule_id="IGV-BANC-003",
        version="2026.1",
        nombre="Uso obligatorio de Medios de Pago Bancarizados (Bancarización)",
        base_legal="Arts. 3, 4 y 8 de la Ley N.° 28194 (TUO D.S. N.° 150-2007-EF) — Umbral S/ 2,000 o US$ 500.",
        por_que_es_importante="Pagar en efectivo operaciones iguales o superiores a S/ 2,000 o US$ 500 produce la pérdida definitiva e insubsanable del crédito fiscal del IGV y del gasto deducible.",
        que_revisar="Adjuntar voucher de transferencia bancaria, depósito en cuenta, cheque no negociable o constancia de pago electrónico a nombre del proveedor.",
    ),
    "IGV-FEHA-004": TaxRuleDefinition(
        rule_id="IGV-FEHA-004",
        version="2026.1",
        nombre="Acreditación de Fehaciencia y Realidad de la Operación",
        base_legal="Art. 18 y Art. 44 del TUO de la Ley del IGV; Jurisprudencia reiterada del Tribunal Fiscal (RTF).",
        por_que_es_importante="Ante una fiscalización de SUNAT, la sola factura y el pago no bastan; el contribuyente debe demostrar con documentación fehaciente que el bien ingresó o el servicio se prestó efectivamente.",
        que_revisar="Incorporar al expediente digital la Orden de Compra, Guía de Remisión (para bienes) o Acta de Conformidad / Informe entregable (para servicios).",
    ),
    "IGV-CAUS-005": TaxRuleDefinition(
        rule_id="IGV-CAUS-005",
        version="2026.1",
        nombre="Principio de Causalidad y Destino a Operaciones Gravadas",
        base_legal="Art. 18 inc. a) del TUO de la Ley del IGV y Art. 37 del TUO de la Ley del Impuesto a la Renta.",
        por_que_es_importante="Solo otorga crédito fiscal aquella adquisición que constituya gasto o costo para la empresa y se destine a operaciones por las que se deba pagar el impuesto.",
        que_revisar="Documentar la vinculación directa de la compra con el giro del negocio de la MYPE y confirmar que no corresponde a gastos personales o ajenos a la actividad.",
    ),
}
