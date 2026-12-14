"""Endpoints de salud (sin autenticación, para Docker healthcheck)."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.config import get_settings
from app.infrastructure.database import engine
from app.presentation.schemas import SaludResponse

router = APIRouter(tags=["Salud"])
settings = get_settings()


@router.get("/health", response_model=SaludResponse, summary="Salud de API + PostgreSQL")
def health() -> SaludResponse | JSONResponse:
    try:
        with engine.connect() as conexion:
            conexion.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001
        return JSONResponse(
            status_code=503,
            content={
                "status": "degraded",
                "database": "down",
                "servicio": settings.otel_service_name,
                "version": settings.app_version,
                "environment": settings.environment,
                "detalle": str(exc),
            },
        )
    return SaludResponse(
        status="ok",
        database="ok",
        servicio=settings.otel_service_name,
        version=settings.app_version,
        environment=settings.environment,
    )


@router.get("/health/live", summary="Liveness probe")
def live() -> dict[str, str]:
    return {"status": "alive"}
