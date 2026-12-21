"""Manejadores globales de excepciones.

# [SOLID - S] La traducción error-de-negocio -> HTTP vive en un único lugar.
Devuelven JSON uniforme `{error, mensaje, trace_id}` y registran el evento
con el trace_id correspondiente para poder saltar a Tempo desde Loki.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.domain.exceptions import ErrorDominio
from app.infrastructure.telemetry import registrar_excepcion_en_span, trace_id_actual

logger = logging.getLogger("fintech.exceptions")


# [OBSERVABILIDAD - CORRELACIÓN] Todo error devuelve el trace_id del span actual.
def _cuerpo(codigo: str, mensaje: str, detalle=None) -> dict:
    trace_id, _ = trace_id_actual()
    cuerpo = {"error": codigo, "mensaje": mensaje, "trace_id": trace_id}
    if detalle is not None:
        cuerpo["detalle"] = detalle
    return cuerpo


def registrar_manejadores(app: FastAPI) -> None:
    # [SOLID - S] Un único lugar traduce excepción de dominio -> HTTP.
    @app.exception_handler(ErrorDominio)
    async def manejar_error_dominio(request: Request, exc: ErrorDominio) -> JSONResponse:
        registrar_excepcion_en_span(exc)
        cuerpo = _cuerpo(exc.codigo, exc.mensaje, exc.detalle)
        if exc.status_code >= 500:
            logger.error(
                "Error de dominio: %s",
                exc.mensaje,
                extra={"path": request.url.path, "status_code": exc.status_code},
                exc_info=exc,
            )
        else:
            logger.warning(
                "Error de negocio: %s",
                exc.mensaje,
                extra={"path": request.url.path, "status_code": exc.status_code},
            )
        # [AUTENTICACIÓN] Un 401 se devuelve con el reto estándar WWW-Authenticate.
        headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
        return JSONResponse(status_code=exc.status_code, content=jsonable_encoder(cuerpo), headers=headers)

    @app.exception_handler(RequestValidationError)
    async def manejar_validacion(request: Request, exc: RequestValidationError) -> JSONResponse:
        logger.warning(
            "Error de validación de entrada en %s: %s",
            request.url.path,
            exc.errors(),
        )
        return JSONResponse(
            status_code=422,
            content=jsonable_encoder(
                _cuerpo(
                    "VALIDACION",
                    "Los datos enviados no cumplen el contrato de la API.",
                    exc.errors(),
                )
            ),
        )

    @app.exception_handler(IntegrityError)
    async def manejar_integridad(request: Request, exc: IntegrityError) -> JSONResponse:
        registrar_excepcion_en_span(exc)
        logger.error("Violación de integridad en %s", request.url.path, exc_info=exc)
        return JSONResponse(
            status_code=409,
            content=_cuerpo(
                "CONFLICTO_INTEGRIDAD",
                "Una restricción de la base de datos impidió completar la operación.",
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def manejar_http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_cuerpo("HTTP_ERROR", str(exc.detail)),
            headers=getattr(exc, "headers", None),
        )

    # [OBSERVABILIDAD - LOGS] Error no controlado con traceback y trace_id.
    @app.exception_handler(Exception)
    async def manejar_inesperado(request: Request, exc: Exception) -> JSONResponse:
        registrar_excepcion_en_span(exc)
        logger.error(
            "Excepción no controlada en %s: %s",
            request.url.path,
            exc,
            exc_info=exc,
        )
        return JSONResponse(
            status_code=500,
            content=_cuerpo(
                "ERROR_INTERNO",
                "Ocurrió un error no controlado. Revisa los logs/trazas con el trace_id.",
            ),
        )
