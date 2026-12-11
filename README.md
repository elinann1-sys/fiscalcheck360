# FiscalCheck 360

Plataforma de control tributario preventivo del crédito fiscal del IGV, orientada a micro y pequeñas empresas (MYPE) en el Perú.

**Hackathon Interno Tributario y Aduanero 2026**  
Eje 5 · UPAO Contabilidad y Finanzas · Trujillo, Perú

## Propósito

FiscalCheck 360 ayuda a la MYPE a revisar, antes de usar el crédito fiscal del IGV, la consistencia de sus comprobantes y registros. La Fase 1 deja lista la arquitectura base y el entorno de desarrollo. Los modelos de datos, las reglas tributarias y las interfaces quedan para fases posteriores.

## Stack

- Python 3.11+
- FastAPI
- SQLModel (SQLite en desarrollo)
- Pydantic Settings
- Uvicorn

## Estructura

```
app/
  core/                 Configuración de la aplicación
  database/             Sesión y acceso a datos
  models/               Modelos de persistencia
  schemas/              Contratos de entrada y salida
  engine/
    rules/              Reglas de control
    validators/         Validaciones
    risk_analyzer/      Análisis de riesgo
    estimators/         Estimaciones
  services/             Casos de uso
  routers/              Endpoints HTTP
  integrations/
    sunat/              Integración SUNAT
    ocr/                Lectura de documentos
  templates/            Plantillas
scripts/                Utilidades de operación
tests/
  unit/
  integration/
  fixtures/
storage/uploads/        Archivos cargados
migrations/             Migraciones de esquema
docs/
  architecture/
  legal/
```

## Requisitos

- Windows 10 o superior
- Python 3.11 o superior disponible como `python` en la terminal
- Git

## Arranque

Desde la raíz del proyecto:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
```

El archivo `.env` de desarrollo ya puede existir en el repositorio local. No debe versionarse: está listado en `.gitignore`. Ajuste `SECRET_KEY` antes de cualquier despliegue.

Levantar el servidor de desarrollo:

```powershell
.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Comprobación:

```text
GET http://127.0.0.1:8000/health
```

Respuesta esperada:

```json
{
  "status": "ok",
  "app": "FiscalCheck 360",
  "version": "0.1.0",
  "environment": "development"
}
```

Documentación interactiva de la API: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

## Configuración

| Variable | Uso |
| --- | --- |
| `APP_NAME` | Nombre público de la aplicación |
| `APP_VERSION` | Versión expuesta en salud y OpenAPI |
| `APP_ENV` | Entorno (`development`, `staging`, `production`) |
| `DEBUG` | Modo de depuración de FastAPI |
| `SECRET_KEY` | Clave para firmar tokens. Cambiarla fuera de desarrollo |
| `ALGORITHM` | Algoritmo JWT |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Vigencia del token de acceso |
| `DATABASE_URL` | Cadena de conexión SQLAlchemy/SQLModel |
| `MAX_UPLOAD_SIZE_BYTES` | Tamaño máximo de carga (15 MB por defecto) |
| `UPLOAD_DIR` | Directorio de archivos cargados |

## Estado de esta fase

Fase 1 cubre la estructura de paquetes, la configuración, el endpoint de salud y el entorno virtual. No incluye modelos de base de datos, reglas del crédito fiscal ni interfaces HTML.
