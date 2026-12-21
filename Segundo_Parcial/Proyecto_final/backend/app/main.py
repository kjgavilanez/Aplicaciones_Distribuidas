"""Punto de entrada de la API NovaPay.

Ensambla las capas: configura logging, monta routers, instrumenta métricas y
trazas, y garantiza que PostgreSQL esté listo antes de aceptar tráfico.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator

from app.config import get_settings
from app.infrastructure.database import cerrar_conexiones, engine, inicializar_base_de_datos
from app.infrastructure.logging_config import configurar_logging
from app.infrastructure.telemetry import configurar_telemetria
from app.presentation.exception_handlers import registrar_manejadores
from app.presentation.middleware import RegistroPeticionesMiddleware
from app.presentation.routers import auth, cuentas, salud, transferencias

settings = get_settings()
# [OBSERVABILIDAD - LOGS] Logs JSON desde el arranque (stdout + Loki).
configurar_logging(settings)
logger = logging.getLogger("fintech.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Iniciando %s v%s...", settings.app_name, settings.app_version)
    inicializar_base_de_datos()
    logger.info("Aplicación lista para recibir tráfico.")
    try:
        yield
    finally:
        logger.info("Apagando aplicación...")
        cerrar_conexiones()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Backend Fintech de demostración con Arquitectura Limpia Modular. "
        "Incluye transferencias ACID, autenticación Keycloak y observabilidad "
        "completa (logs Loki, métricas Prometheus, trazas Tempo)."
    ),
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    openapi_tags=[
        {"name": "Salud", "description": "Liveness/readiness sin autenticación."},
        {"name": "Autenticación", "description": "Perfil del usuario autenticado con Keycloak."},
        {"name": "Cuentas", "description": "Consulta de saldo e historial (solo lectura)."},
        {"name": "Transferencias", "description": "Transferencias atómicas con estrategias de comisión."},
    ],
)

# CORS para pruebas directas al backend desde otras herramientas.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Trace-Id"],
)

app.add_middleware(RegistroPeticionesMiddleware)
registrar_manejadores(app)

app.include_router(salud.router)
app.include_router(auth.router)
app.include_router(cuentas.router)
app.include_router(transferencias.router)


@app.get("/", include_in_schema=False)
def raiz() -> dict[str, str]:
    return {
        "servicio": settings.app_name,
        "version": settings.app_version,
        "docs": "/docs",
        "salud": "/health",
        "metricas": "/metrics",
    }


# [OBSERVABILIDAD - MÉTRICAS] Expone /metrics; Prometheus lo scrapea (pilar 2/3).
Instrumentator(
    should_group_status_codes=True,
    should_ignore_untemplated=True,
    should_instrument_requests_inprogress=True,
    inprogress_name="http_requests_inprogress",
).instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)

# [TELEMETRÍA] Trazas y spans SQL -> Collector -> Tempo (pilar 3/3).
configurar_telemetria(app, settings, engine)
