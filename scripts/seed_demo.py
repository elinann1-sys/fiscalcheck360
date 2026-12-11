from datetime import date, datetime, timezone
from decimal import Decimal
from sqlmodel import Session, select
from app.database.connection import create_db_and_tables, engine
from app.models import (
    AuditLog,
    Company,
    OperationType,
    Purchase,
    RiskLevel,
    Supplier,
    User,
    UserRole,
)


def seed_database() -> None:
    create_db_and_tables()
    with Session(engine) as session:
        existing_company = session.exec(
            select(Company).where(Company.ruc == "20601234567")
        ).first()
        if existing_company:
            print("Los datos demo ya existen en la base de datos.")
            return

        # 1. Empresa MYPE en Trujillo
        company = Company(
            ruc="20601234567",
            razon_social="INVERSIONES TEXTILES DEL NORTE S.A.C.",
            nombre_comercial="Textiles Norte Trujillo",
            regimen_tributario="MYPE Tributario",
            departamento="La Libertad",
            provincia="Trujillo",
        )
        session.add(company)
        session.commit()
        session.refresh(company)

        # 2. Usuarios con distintos roles
        contador = User(
            company_id=company.id,
            email="contador@textilesnorte.pe",
            full_name="CPC Ever Liñán Nicasio",
            hashed_password="demo_hashed_password_123",
            role=UserRole.CONTADOR,
        )
        asistente = User(
            company_id=company.id,
            email="asistente@textilesnorte.pe",
            full_name="María Fernanda Rojas",
            hashed_password="demo_hashed_password_123",
            role=UserRole.ASISTENTE,
        )
        session.add(contador)
        session.add(asistente)
        session.commit()
        session.refresh(contador)

        # 3. Proveedores con distintos perfiles tributarios
        prov_ok = Supplier(
            company_id=company.id,
            ruc="20512345678",
            razon_social="HILANDERÍA PERUANA DEL PACÍFICO S.A.",
            estado_contribuyente="ACTIVO",
            condicion_domicilio="HABIDO",
            actividad_economica="Fabricación de hilados y fibras textiles",
            ultima_verificacion_sunat=datetime.now(timezone.utc),
        )
        prov_no_habido = Supplier(
            company_id=company.id,
            ruc="20609988776",
            razon_social="SERVICIOS GENERALES Y CONSULTORÍA EXPRESS E.I.R.L.",
            estado_contribuyente="ACTIVO",
            condicion_domicilio="NO HABIDO",
            actividad_economica="Actividades de consultoría de gestión",
            ultima_verificacion_sunat=datetime.now(timezone.utc),
        )
        prov_baja = Supplier(
            company_id=company.id,
            ruc="20481122334",
            razon_social="SUMINISTROS INDUSTRIALES MOCHE S.R.L.",
            estado_contribuyente="BAJA DE OFICIO",
            condicion_domicilio="NO HALLADO",
            actividad_economica="Venta al por mayor de maquinaria",
            ultima_verificacion_sunat=datetime.now(timezone.utc),
        )
        session.add_all([prov_ok, prov_no_habido, prov_baja])
        session.commit()
        session.refresh(prov_ok)
        session.refresh(prov_no_habido)
        session.refresh(prov_baja)

        # 4. Operaciones de compra para evaluación preventiva
        purchases = [
            Purchase(
                company_id=company.id,
                supplier_id=prov_ok.id,
                tipo_comprobante="01",
                serie="F001",
                numero="0004521",
                fecha_emision=date(2026, 11, 15),
                moneda="PEN",
                base_imponible=Decimal("10000.00"),
                igv=Decimal("1800.00"),
                importe_total=Decimal("11800.00"),
                tipo_operacion=OperationType.BIEN,
                descripcion_operacion="Compra de 500 kg de hilo de algodón peinado para confección",
                causalidad_acreditada=True,
                tiene_orden_compra=True,
                tiene_guia_remision=True,
                tiene_acta_conformidad=True,
                tiene_evidencia_pago=True,
                medio_pago_bancarizado="Transferencia BCP",
                nivel_riesgo=RiskLevel.PENDIENTE,
            ),
            Purchase(
                company_id=company.id,
                supplier_id=prov_no_habido.id,
                tipo_comprobante="01",
                serie="E001",
                numero="000089",
                fecha_emision=date(2026, 11, 20),
                moneda="PEN",
                base_imponible=Decimal("8500.00"),
                igv=Decimal("1530.00"),
                importe_total=Decimal("10030.00"),
                tipo_operacion=OperationType.SERVICIO,
                descripcion_operacion="Consultoría comercial y estudio de mercado regional",
                causalidad_acreditada=True,
                tiene_orden_compra=True,
                tiene_guia_remision=False,
                tiene_acta_conformidad=False,
                tiene_evidencia_pago=False,
                nivel_riesgo=RiskLevel.PENDIENTE,
            ),
            Purchase(
                company_id=company.id,
                supplier_id=prov_baja.id,
                tipo_comprobante="01",
                serie="F002",
                numero="000112",
                fecha_emision=date(2026, 12, 2),
                moneda="PEN",
                base_imponible=Decimal("4200.00"),
                igv=Decimal("756.00"),
                importe_total=Decimal("4956.00"),
                tipo_operacion=OperationType.BIEN,
                descripcion_operacion="Repuestos para remalladora industrial",
                causalidad_acreditada=True,
                tiene_orden_compra=False,
                tiene_guia_remision=False,
                tiene_acta_conformidad=False,
                tiene_evidencia_pago=False,
                nivel_riesgo=RiskLevel.PENDIENTE,
            ),
            Purchase(
                company_id=company.id,
                supplier_id=prov_ok.id,
                tipo_comprobante="01",
                serie="F001",
                numero="0004610",
                fecha_emision=date(2026, 12, 5),
                moneda="PEN",
                base_imponible=Decimal("2000.00"),
                igv=Decimal("320.00"),  # Error de cálculo IGV (debería ser 360.00)
                importe_total=Decimal("2320.00"),
                tipo_operacion=OperationType.BIEN,
                descripcion_operacion="Lote de tintes y fijadores textiles",
                causalidad_acreditada=True,
                tiene_orden_compra=True,
                tiene_guia_remision=True,
                tiene_acta_conformidad=True,
                tiene_evidencia_pago=True,
                medio_pago_bancarizado="Transferencia BBVA",
                nivel_riesgo=RiskLevel.PENDIENTE,
            ),
        ]
        session.add_all(purchases)
        session.commit()

        # 5. Registro inicial en AuditLog
        audit = AuditLog(
            company_id=company.id,
            user_id=contador.id,
            entidad="Company",
            entidad_id=company.id,
            accion="CARGA_INICIAL_DEMO",
            detalle="Carga inicial de entorno de demostración MYPE Trujillo con 3 proveedores y 4 operaciones de compra.",
        )
        session.add(audit)
        session.commit()
        print(f"Seeder completado: Empresa '{company.razon_social}' con 4 compras registradas.")


if __name__ == "__main__":
    seed_database()
