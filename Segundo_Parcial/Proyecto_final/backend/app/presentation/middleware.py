"""Middleware HTTP de observabilidad: log JSON por request + trace_id.

No registra latencia de /metrics ni de los healthchecks para no contaminar
las gráficas de negocio.
"""

from __future__ import annotations

import logging
import time

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

from app.infrastructure.telemetry import trace_id_actual

logger = logging.getLogger("fintech.http")

RUTAS_IGNORADAS = ("/metrics", "/health", "/health/live", "/favicon.ico")


# [OBSERVABILIDAD - LOGS] Un log JSON por request con duración y status.
class RegistroPeticionesMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        inicio = time.perf_counter()
        response = await call_next(request)
        duracion_ms = round((time.perf_counter() - inicio) * 1000, 2)

        trace_id, _ = trace_id_actual()
        if trace_id:
            # [OBSERVABILIDAD - CORRELACIÓN] El cliente recibe el trace_id en X-Trace-Id.
            response.headers["X-Trace-Id"] = trace_id

        if request.url.path not in RUTAS_IGNORADAS:
            # [OBSERVABILIDAD - LOGS] Evento HTTP enriquecido para Loki.
            logger.info(
                "%s %s -> %s",
                request.method,
                request.url.path,
                response.status_code,
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": duracion_ms,
                    "client_ip": request.client.host if request.client else None,
                },
            )
        return response
