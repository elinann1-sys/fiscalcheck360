from datetime import date
from decimal import Decimal
from sqlmodel import Session, SQLModel, create_engine, select
from app.models import AuditLog, Company, OperationType, Purchase, RiskLevel, Supplier


def test_multi_company_isolation_and_persistence() -> None:
    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)

    with Session(engine) as session:
        c1 = Company(ruc="20111111111", razon_social="MYPE ALFA S.A.C.")
        c2 = Company(ruc="20222222222", razon_social="MYPE BETA S.A.C.")
        session.add_all([c1, c2])
        session.commit()
        session.refresh(c1)
        session.refresh(c2)

        s1 = Supplier(company_id=c1.id, ruc="20333333333", razon_social="PROVEEDOR UNO S.A.")
        session.add(s1)
        session.commit()
        session.refresh(s1)

        p1 = Purchase(
            company_id=c1.id,
            supplier_id=s1.id,
            serie="F001",
            numero="0001",
            fecha_emision=date(2026, 12, 1),
            base_imponible=Decimal("1000.00"),
            igv=Decimal("180.00"),
            importe_total=Decimal("1180.00"),
            tipo_operacion=OperationType.BIEN,
            descripcion_operacion="Insumos de producción",
        )
        session.add(p1)
        session.commit()
        session.refresh(p1)

        log = AuditLog(
            company_id=c1.id,
            entidad="Purchase",
            entidad_id=p1.id,
            accion="CREACION_COMPRA",
            detalle="Registro preventivo de compra F001-0001",
        )
        session.add(log)
        session.commit()

        compras_c1 = session.exec(select(Purchase).where(Purchase.company_id == c1.id)).all()
        compras_c2 = session.exec(select(Purchase).where(Purchase.company_id == c2.id)).all()

        assert len(compras_c1) == 1
        assert compras_c1[0].nivel_riesgo == RiskLevel.PENDIENTE
        assert len(compras_c2) == 0
