from datetime import date
from decimal import Decimal
from sqlmodel import Session, select
from app.database.connection import create_db_and_tables, engine
from app.engine.validators.tax_evaluator import evaluate_purchase
from app.models import Company, OperationType, Purchase, Supplier


def run_seed() -> None:
    create_db_and_tables()
    with Session(engine) as session:
        existing = session.exec(select(Company)).first()
        if existing:
            # Asegurar que todas las compras existentes esten evaluadas
            for p in session.exec(select(Purchase)).all():
                evaluate_purchase(session, p)
            return

        company = Company(
            ruc="20601234567",
            razon_social="INVERSIONES TEXTILES DEL NORTE S.A.C.",
            regimen_tributario="RMT - Régimen MYPE Tributario",
            actividad_economica="Fabricación y comercialización de prendas textiles",
        )
        session.add(company)
        session.commit()
        session.refresh(company)

        s1 = Supplier(
            company_id=company.id,
            ruc="20555666777",
            razon_social="ALGODONES DEL NORTE S.A.C.",
            estado_contribuyente="ACTIVO",
            condicion_domicilio="HABIDO",
            actividad_economica="Hilatura y tejedura de fibras textiles",
        )
        s2 = Supplier(
            company_id=company.id,
            ruc="20481928374",
            razon_social="TRANSPORTES Y LOGISTICA MOCHE E.I.R.L.",
            estado_contribuyente="ACTIVO",
            condicion_domicilio="HABIDO",
            actividad_economica="Transporte de carga por carretera",
        )
        s3 = Supplier(
            company_id=company.id,
            ruc="20519876543",
            razon_social="SUMINISTROS INDUSTRIALES CHIMU S.A.C.",
            estado_contribuyente="ACTIVO",
            condicion_domicilio="NO HABIDO",
            actividad_economica="Venta al por mayor de maquinaria textil",
        )
        s4 = Supplier(
            company_id=company.id,
            ruc="20609988776",
            razon_social="CONSULTORES EMPRESARIALES LA LIBERTAD S.R.L.",
            estado_contribuyente="ACTIVO",
            condicion_domicilio="HABIDO",
            actividad_economica="Actividades de consultoría de gestión",
        )
        session.add_all([s1, s2, s3, s4])
        session.commit()
        for s in (s1, s2, s3, s4):
            session.refresh(s)

        demo_purchases = [
            Purchase(
                company_id=company.id,
                supplier_id=s1.id,
                serie="F001",
                numero="0001842",
                fecha_emision=date(2026, 12, 3),
                moneda="PEN",
                base_imponible=Decimal("10000.00"),
                igv=Decimal("1800.00"),
                importe_total=Decimal("11800.00"),
                tipo_operacion=OperationType.BIEN,
                descripcion_operacion="Compra de tela jersey algodón pima 30/1",
                causalidad_acreditada=True,
                tiene_orden_compra=True,
                tiene_guia_remision=True,
                tiene_evidencia_pago=True,
                medio_pago_bancarizado="Transferencia BCP Operación 998123",
            ),
            Purchase(
                company_id=company.id,
                supplier_id=s2.id,
                serie="E001",
                numero="0000089",
                fecha_emision=date(2026, 12, 5),
                moneda="PEN",
                base_imponible=Decimal("3500.00"),
                igv=Decimal("630.00"),
                importe_total=Decimal("4130.00"),
                tipo_operacion=OperationType.SERVICIO,
                descripcion_operacion="Flete interprovincial Trujillo - Lima",
                causalidad_acreditada=True,
                tiene_orden_compra=True,
                tiene_acta_conformidad=False,
                tiene_evidencia_pago=False,
                medio_pago_bancarizado=None,
            ),
            Purchase(
                company_id=company.id,
                supplier_id=s3.id,
                serie="F002",
                numero="0000415",
                fecha_emision=date(2026, 12, 7),
                moneda="PEN",
                base_imponible=Decimal("9200.00"),
                igv=Decimal("1656.00"),
                importe_total=Decimal("10856.00"),
                tipo_operacion=OperationType.BIEN,
                descripcion_operacion="Repuestos y agujas para remalladora industrial",
                causalidad_acreditada=True,
                tiene_orden_compra=True,
                tiene_guia_remision=True,
                tiene_evidencia_pago=True,
                medio_pago_bancarizado="Transferencia Interbank 445120",
            ),
            Purchase(
                company_id=company.id,
                supplier_id=s4.id,
                serie="F001",
                numero="0004610",
                fecha_emision=date(2026, 12, 9),
                moneda="PEN",
                base_imponible=Decimal("2000.00"),
                igv=Decimal("320.00"),  # Error aritmetico intencional (deberia ser 360.00)
                importe_total=Decimal("2320.00"),
                tipo_operacion=OperationType.SERVICIO,
                descripcion_operacion="Asesoría en costos textiles",
                causalidad_acreditada=True,
                tiene_orden_compra=True,
                tiene_acta_conformidad=True,
                tiene_evidencia_pago=True,
                medio_pago_bancarizado="Transferencia BBVA 778899",
            ),
        ]
        for p in demo_purchases:
            session.add(p)
        session.commit()

        for p in demo_purchases:
            session.refresh(p)
            evaluate_purchase(session, p)


if __name__ == "__main__":
    run_seed()
