from datetime import date
from decimal import Decimal
from sqlmodel import Session, SQLModel, create_engine
from app.engine.estimators.impact_estimator import calculate_fiscal_summary
from app.engine.validators.tax_evaluator import evaluate_purchase
from app.models import Company, OperationType, Purchase, RiskLevel, Supplier


def test_tax_engine_rules_and_traffic_light() -> None:
    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)

    with Session(engine) as session:
        c = Company(ruc="20601234567", razon_social="MYPE TEST S.A.C.")
        session.add(c)
        session.commit()
        session.refresh(c)

        s_ok = Supplier(
            company_id=c.id,
            ruc="20512345678",
            razon_social="PROVEEDOR ACTIVO HABIDO S.A.",
            estado_contribuyente="ACTIVO",
            condicion_domicilio="HABIDO",
        )
        s_bad = Supplier(
            company_id=c.id,
            ruc="20481122334",
            razon_social="PROVEEDOR BAJA S.R.L.",
            estado_contribuyente="BAJA DE OFICIO",
            condicion_domicilio="NO HABIDO",
        )
        session.add_all([s_ok, s_bad])
        session.commit()
        session.refresh(s_ok)
        session.refresh(s_bad)

        # Caso 1: Operación perfecta -> VERDE
        p_verde = Purchase(
            company_id=c.id,
            supplier_id=s_ok.id,
            serie="F001",
            numero="001",
            fecha_emision=date(2026, 12, 1),
            base_imponible=Decimal("5000.00"),
            igv=Decimal("900.00"),
            importe_total=Decimal("5900.00"),
            tipo_operacion=OperationType.BIEN,
            descripcion_operacion="Materia prima textil",
            causalidad_acreditada=True,
            tiene_orden_compra=True,
            tiene_guia_remision=True,
            tiene_evidencia_pago=True,
            medio_pago_bancarizado="Transferencia BCP",
        )
        # Caso 2: Falta solo Guía de Remisión (monto < 2000) -> AMARILLO
        p_amarillo = Purchase(
            company_id=c.id,
            supplier_id=s_ok.id,
            serie="F001",
            numero="002",
            fecha_emision=date(2026, 12, 2),
            base_imponible=Decimal("1000.00"),
            igv=Decimal("180.00"),
            importe_total=Decimal("1180.00"),
            tipo_operacion=OperationType.BIEN,
            descripcion_operacion="Insumos menores",
            causalidad_acreditada=True,
            tiene_orden_compra=True,
            tiene_guia_remision=False,
        )
        # Caso 3: Proveedor Baja + Sin Bancarizar -> ROJO
        p_rojo = Purchase(
            company_id=c.id,
            supplier_id=s_bad.id,
            serie="F002",
            numero="003",
            fecha_emision=date(2026, 12, 3),
            base_imponible=Decimal("4000.00"),
            igv=Decimal("720.00"),
            importe_total=Decimal("4720.00"),
            tipo_operacion=OperationType.SERVICIO,
            descripcion_operacion="Mantenimiento",
            causalidad_acreditada=True,
        )
        session.add_all([p_verde, p_amarillo, p_rojo])
        session.commit()
        session.refresh(p_verde)
        session.refresh(p_amarillo)
        session.refresh(p_rojo)

        evaluate_purchase(session, p_verde)
        evaluate_purchase(session, p_amarillo)
        evaluate_purchase(session, p_rojo)

        assert p_verde.nivel_riesgo == RiskLevel.VERDE
        assert p_amarillo.nivel_riesgo == RiskLevel.AMARILLO
        assert p_rojo.nivel_riesgo == RiskLevel.ROJO

        summary = calculate_fiscal_summary(session, c.id)
        assert summary["igv_credito_protegido"] == 900.00
        assert summary["igv_riesgo_moderado"] == 180.00
        assert summary["igv_riesgo_critico_reparo"] == 720.00
