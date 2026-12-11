from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from app.core.config import settings
from app.database.connection import create_db_and_tables
from app.routers.api import router as api_router
import app.models  # noqa: F401


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "Plataforma inteligente de control tributario preventivo para MYPE "
        "(verificación de compras y protección del crédito fiscal del IGV)."
    ),
    lifespan=lifespan,
)

templates = Jinja2Templates(directory="app/templates")
app.include_router(api_router)


@app.get("/", response_class=HTMLResponse, tags=["Interfaz Web"])
def dashboard_view(request: Request):
    """Panel ejecutivo de control tributario preventivo."""
    return templates.TemplateResponse(request=request, name="dashboard.html")


@app.get("/health", tags=["Sistema"])
def health_check() -> dict:
    """Verifica el estado operativo del servicio y su entorno."""
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.APP_ENV,
    }
