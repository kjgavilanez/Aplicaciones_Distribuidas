from __future__ import annotations

import asyncio
import logging
import os
import random
import time
import uuid
from contextlib import asynccontextmanager
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException
from opentelemetry.trace import Status, StatusCode
from pydantic import BaseModel, Field

from logging_setup import setup_logging
from telemetry import (
    SERVICE_NAME,
    configure_tracing,
    force_flush_tracing,
    get_tracer,
)

setup_logging(SERVICE_NAME)
logger = logging.getLogger(SERVICE_NAME)

LATENCY_THRESHOLD_MS = int(os.getenv("LATENCY_THRESHOLD_MS", "2000"))
LATENCY_MIN_SECONDS = float(os.getenv("LATENCY_MIN_SECONDS", "2.5"))
LATENCY_MAX_SECONDS = float(os.getenv("LATENCY_MAX_SECONDS", "3.0"))


class PagoRechazadoError(Exception):
    """Excepcion de negocio controlada para el escenario de error."""

    def __init__(self, mensaje: str, codigo: str, transaccion_id: str) -> None:
        super().__init__(mensaje)
        self.codigo = codigo
        self.transaccion_id = transaccion_id


class PagoRequest(BaseModel):
    pedido_id: str = Field(..., min_length=1, max_length=64)
    cliente_id: str = Field(..., min_length=1, max_length=64)
    monto: float = Field(..., gt=0)
    escenario: Literal["exitoso", "latencia", "error"] = "exitoso"

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "pedido_id": "PED-ABC1234567",
                    "cliente_id": "CLI-001",
                    "monto": 149.99,
                    "escenario": "exitoso",
                }
            ]
        }
    }


class PagoResponse(BaseModel):
    transaccion_id: str
    pedido_id: str
    cliente_id: str
    monto: float
    estado: str
    escenario: str
    duracion_ms: float
    mensaje: str
    advertencia: Optional[str] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(
        "servicio_pagos_iniciado",
        extra={
            "context": {
                "puerto": 8001,
                "latencia_umbral_ms": LATENCY_THRESHOLD_MS,
            }
        },
    )
    yield
    force_flush_tracing()


app = FastAPI(
    title="Servicio de Pagos",
    description=(
        "Microservicio de procesamiento de pagos. Recibe el contexto de traza "
        "propagado por servicio-pedidos mediante W3C Trace Context."
    ),
    version="1.0.0",
    lifespan=lifespan,
)
configure_tracing(app)
tracer = get_tracer()


@app.get("/health", include_in_schema=False)
async def health() -> dict:
    return {"status": "ok", "service": SERVICE_NAME}


@app.get("/", tags=["Info"], summary="Informacion del servicio")
async def root() -> dict:
    return {
        "service": SERVICE_NAME,
        "version": "1.0.0",
        "endpoints": {
            "procesar_pago": "POST /pagos",
            "health": "GET /health",
            "documentacion": "GET /docs",
        },
        "escenarios": ["exitoso", "latencia", "error"],
    }


@app.post(
    "/pagos",
    response_model=PagoResponse,
    status_code=200,
    tags=["Pagos"],
    summary="Procesar el pago de un pedido",
)
async def procesar_pago(payload: PagoRequest) -> PagoResponse:
    transaccion_id = f"TXN-{uuid.uuid4().hex[:12].upper()}"
    inicio = time.perf_counter()

    with tracer.start_as_current_span("procesar_pago") as span:
        span.set_attribute("pedido_id", payload.pedido_id)
        span.set_attribute("cliente_id", payload.cliente_id)
        span.set_attribute("monto", payload.monto)
        span.set_attribute("escenario", payload.escenario)
        span.set_attribute("transaccion_id", transaccion_id)
        span.set_attribute("componente", "procesamiento-pagos")

        logger.info(
            "pago_recibido",
            extra={
                "context": {
                    "pedido_id": payload.pedido_id,
                    "cliente_id": payload.cliente_id,
                    "monto": payload.monto,
                    "transaccion_id": transaccion_id,
                    "escenario": payload.escenario,
                }
            },
        )

        # ---------------------------------------------------------------
        # Escenario 3: excepcion controlada -> HTTP 402 + span ERROR
        # ---------------------------------------------------------------
        if payload.escenario == "error":
            try:
                raise PagoRechazadoError(
                    mensaje=(
                        "Fondos insuficientes o tarjeta rechazada por la "
                        "entidad bancaria"
                    ),
                    codigo="PAGO_RECHAZADO",
                    transaccion_id=transaccion_id,
                )
            except PagoRechazadoError as exc:
                duracion_ms = round((time.perf_counter() - inicio) * 1000, 2)
                span.set_attribute("duracion_ms", duracion_ms)
                span.set_attribute("error", True)
                span.set_attribute("error.codigo", exc.codigo)
                span.set_attribute("pago.estado", "RECHAZADO")
                span.record_exception(exc)
                span.set_status(Status(StatusCode.ERROR, str(exc)))
                logger.error(
                    "pago_fallido",
                    extra={
                        "context": {
                            "pedido_id": payload.pedido_id,
                            "cliente_id": payload.cliente_id,
                            "monto": payload.monto,
                            "transaccion_id": transaccion_id,
                            "escenario": payload.escenario,
                            "duracion_ms": duracion_ms,
                            "codigo_error": exc.codigo,
                        }
                    },
                    exc_info=True,
                )
                raise HTTPException(
                    status_code=402,
                    detail={
                        "codigo": exc.codigo,
                        "mensaje": str(exc),
                        "transaccion_id": transaccion_id,
                        "pedido_id": payload.pedido_id,
                    },
                ) from exc

        # ---------------------------------------------------------------
        # Escenario 2: latencia simulada de 2.5 a 3.0 s -> WARNING
        # ---------------------------------------------------------------
        if payload.escenario == "latencia":
            retardo_s = random.uniform(LATENCY_MIN_SECONDS, LATENCY_MAX_SECONDS)
            await asyncio.sleep(retardo_s)
            duracion_ms = round((time.perf_counter() - inicio) * 1000, 2)
            span.set_attribute("duracion_ms", duracion_ms)
            span.set_attribute("degradacion", True)
            span.set_attribute("retardo_programado_ms", round(retardo_s * 1000, 2))
            span.set_attribute("pago.estado", "APROBADO")
            span.set_attribute("transaccion_id", transaccion_id)
            logger.warning(
                "latencia_alta_en_pagos",
                extra={
                    "context": {
                        "pedido_id": payload.pedido_id,
                        "cliente_id": payload.cliente_id,
                        "monto": payload.monto,
                        "transaccion_id": transaccion_id,
                        "escenario": payload.escenario,
                        "duracion_ms": duracion_ms,
                        "umbral_ms": LATENCY_THRESHOLD_MS,
                        "retardo_programado_ms": round(retardo_s * 1000, 2),
                    }
                },
            )
            return PagoResponse(
                transaccion_id=transaccion_id,
                pedido_id=payload.pedido_id,
                cliente_id=payload.cliente_id,
                monto=payload.monto,
                estado="APROBADO",
                escenario=payload.escenario,
                duracion_ms=duracion_ms,
                mensaje="Pago aprobado con latencia degradada",
                advertencia=(
                    f"El procesamiento supero el umbral de {LATENCY_THRESHOLD_MS} ms"
                ),
            )

        # ---------------------------------------------------------------
        # Escenario 1: operacion exitosa -> INFO
        # ---------------------------------------------------------------
        await asyncio.sleep(0.15)
        duracion_ms = round((time.perf_counter() - inicio) * 1000, 2)
        span.set_attribute("duracion_ms", duracion_ms)
        span.set_attribute("pago.estado", "APROBADO")
        span.set_attribute("transaccion_id", transaccion_id)
        logger.info(
            "pago_aprobado",
            extra={
                "context": {
                    "pedido_id": payload.pedido_id,
                    "cliente_id": payload.cliente_id,
                    "monto": payload.monto,
                    "transaccion_id": transaccion_id,
                    "escenario": payload.escenario,
                    "duracion_ms": duracion_ms,
                    "estado": "APROBADO",
                }
            },
        )
        return PagoResponse(
            transaccion_id=transaccion_id,
            pedido_id=payload.pedido_id,
            cliente_id=payload.cliente_id,
            monto=payload.monto,
            estado="APROBADO",
            escenario=payload.escenario,
            duracion_ms=duracion_ms,
            mensaje="Pago aprobado correctamente",
        )
