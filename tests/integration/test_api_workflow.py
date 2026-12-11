from pathlib import Path
from fastapi.testclient import TestClient
from app.main import app


def test_dashboard_and_api_endpoints() -> None:
    with TestClient(app) as client:
        r_home = client.get("/")
        assert r_home.status_code == 200
        assert "FiscalCheck 360" in r_home.text

        r_summary = client.get("/api/summary")
        assert r_summary.status_code == 200
        data = r_summary.json()
        assert "igv_total_evaluado" in data

        xml_sample = Path("tests/fixtures/factura_demo_sunat.xml").read_bytes()
        r_upload = client.post(
            "/api/purchases/upload",
            files={"file": ("factura_demo_sunat.xml", xml_sample, "application/xml")},
            data={
                "company_id": "1",
                "tipo_operacion": "BIEN",
                "tiene_orden_compra": "true",
                "tiene_guia_remision": "true",
                "tiene_evidencia_pago": "true",
                "medio_pago_bancarizado": "Transferencia BCP",
            },
        )
        assert r_upload.status_code == 200
        assert r_upload.json()["nivel_riesgo"] == "VERDE"
