from __future__ import annotations

import logging
import os
import time
import uuid
from contextlib import asynccontextmanager
from typing import Literal, Optional

import httpx
from fastapi import FastAPI, HTTPException, Request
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

PAGOS_URL = os.getenv("PAGOS_URL", "http://servicio-pagos:8001")
LATENCY_THRESHOLD_MS = int(os.getenv("LATENCY_THRESHOLD_MS", "2000"))
HTTP_TIMEOUT_SECONDS = float(os.getenv("HTTP_TIMEOUT_SECONDS", "15"))


class PagoRechazadoError(Exception):
    """Error de negocio: el servicio de pagos rechazo la transaccion."""

    def __init__(
        self,
        mensaje: str,
        codigo: str = "PAGO_RECHAZADO",
        transaccion_id: Optional[str] = None,
    ) -> None:
        super().__init__(mensaje)
        self.codigo = codigo
        self.transaccion_id = transaccion_id


class PedidoRequest(BaseModel):
    cliente_id: str = Field(
        ..., min_length=1, max_length=64, description="Identificador del cliente"
    )
    monto: float = Field(..., gt=0, description="Monto total del pedido")
    escenario: Literal["exitoso", "latencia", "error"] = Field(
        "exitoso",
        description="Escenario a simular: exitoso, latencia o error",
    )
    descripcion: Optional[str] = Field(
        None, max_length=200, description="Detalle opcional del pedido"
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "cliente_id": "CLI-001",
                    "monto": 149.99,
                    "escenario": "exitoso",
                    "descripcion": "Compra de prueba",
                }
            ]
        }
    }


class PedidoResponse(BaseModel):
    pedido_id: str
    transaccion_id: str
    cliente_id: str
    monto: float
    estado: str
    escenario: str
    duracion_ms: float
    mensaje: str
    advertencia: Optional[str] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http = httpx.AsyncClient(timeout=HTTP_TIMEOUT_SECONDS)
    logger.info(
        "servicio_pedidos_iniciado",
        extra={"context": {"puerto": 8000, "pagos_url": PAGOS_URL}},
    )
    yield
    await app.state.http.aclose()
    force_flush_tracing()


app = FastAPI(
    title="Servicio de Pedidos",
    description=(
        "Microservicio de gestion de pedidos. Orquesta el pago llamando "
        "por HTTP a servicio-pagos y propaga el contexto W3C Trace Context."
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
            "crear_pedido": "POST /pedidos",
            "health": "GET /health",
            "documentacion": "GET /docs",
        },
        "pagos_url": PAGOS_URL,
    }


@app.post(
    "/pedidos",
    response_model=PedidoResponse,
    status_code=200,
    tags=["Pedidos"],
    summary="Crear un pedido y procesar su pago",
)
async def crear_pedido(payload: PedidoRequest, request: Request) -> PedidoResponse:
    pedido_id = f"PED-{uuid.uuid4().hex[:10].upper()}"
    inicio = time.perf_counter()

    with tracer.start_as_current_span("crear_pedido") as span:
        span.set_attribute("pedido_id", pedido_id)
        span.set_attribute("cliente_id", payload.cliente_id)
        span.set_attribute("monto", payload.monto)
        span.set_attribute("escenario", payload.escenario)
        span.set_attribute("componente", "gestion-pedidos")

        logger.info(
            "pedido_recibido",
            extra={
                "context": {
                    "pedido_id": pedido_id,
                    "cliente_id": payload.cliente_id,
                    "monto": payload.monto,
                    "escenario": payload.escenario,
                }
            },
        )

        try:
            respuesta = await request.app.state.http.post(
                f"{PAGOS_URL}/pagos",
                json={
                    "pedido_id": pedido_id,
                    "cliente_id": payload.cliente_id,
                    "monto": payload.monto,
                    "escenario": payload.escenario,
                },
                headers={"X-Pedido-Id": pedido_id},
            )
        except httpx.HTTPError as exc:
            duracion_ms = round((time.perf_counter() - inicio) * 1000, 2)
            span.set_attribute("duracion_ms", duracion_ms)
            span.set_attribute("error", True)
            span.record_exception(exc)
            span.set_status(
                Status(
                    StatusCode.ERROR,
                    f"Error de comunicacion con servicio-pagos: {exc}",
                )
            )
            logger.error(
                "error_comunicacion_con_pagos",
                extra={
                    "context": {
                        "pedido_id": pedido_id,
                        "cliente_id": payload.cliente_id,
                        "monto": payload.monto,
                        "escenario": payload.escenario,
                        "duracion_ms": duracion_ms,
                        "codigo_error": "PAGOS_NO_DISPONIBLE",
                    }
                },
                exc_info=True,
            )
            raise HTTPException(
                status_code=502,
                detail={
                    "codigo": "PAGOS_NO_DISPONIBLE",
                    "mensaje": "No fue posible comunicarse con el servicio de pagos",
                    "pedido_id": pedido_id,
                },
            ) from exc

        duracion_ms = round((time.perf_counter() - inicio) * 1000, 2)
        span.set_attribute("duracion_ms", duracion_ms)
        span.set_attribute("http.status_code", respuesta.status_code)

        try:
            if respuesta.status_code >= 400:
                detalle = respuesta.json().get("detail", {})
                if isinstance(detalle, str):
                    detalle = {"mensaje": detalle}
                raise PagoRechazadoError(
                    mensaje=detalle.get("mensaje", "El pago fue rechazado"),
                    codigo=detalle.get("codigo", "PAGO_RECHAZADO"),
                    transaccion_id=detalle.get("transaccion_id"),
                )

            datos = respuesta.json()
            transaccion_id = datos.get("transaccion_id", "DESCONOCIDA")
            span.set_attribute("transaccion_id", transaccion_id)
            span.set_attribute("pago.estado", datos.get("estado", "DESCONOCIDO"))

            contexto = {
                "pedido_id": pedido_id,
                "cliente_id": payload.cliente_id,
                "monto": payload.monto,
                "transaccion_id": transaccion_id,
                "escenario": payload.escenario,
                "duracion_ms": duracion_ms,
            }

            if payload.escenario == "latencia" or duracion_ms >= LATENCY_THRESHOLD_MS:
                span.set_attribute("degradacion", True)
                logger.warning(
                    "latencia_alta_en_pedido",
                    extra={
                        "context": {
                            **contexto,
                            "umbral_ms": LATENCY_THRESHOLD_MS,
                            "pago_duracion_ms": datos.get("duracion_ms"),
                        }
                    },
                )
                return PedidoResponse(
                    pedido_id=pedido_id,
                    transaccion_id=transaccion_id,
                    cliente_id=payload.cliente_id,
                    monto=payload.monto,
                    estado="CONFIRMADO_CON_ADVERTENCIA",
                    escenario=payload.escenario,
                    duracion_ms=duracion_ms,
                    mensaje="Pedido confirmado, pero el pago presento latencia alta",
                    advertencia=(
                        f"La operacion supero el umbral de {LATENCY_THRESHOLD_MS} ms"
                    ),
                )

            logger.info(
                "pedido_confirmado",
                extra={"context": {**contexto, "estado": "CONFIRMADO"}},
            )
            return PedidoResponse(
                pedido_id=pedido_id,
                transaccion_id=transaccion_id,
                cliente_id=payload.cliente_id,
                monto=payload.monto,
                estado="CONFIRMADO",
                escenario=payload.escenario,
                duracion_ms=duracion_ms,
                mensaje="Pedido creado y pago aprobado correctamente",
            )

        except PagoRechazadoError as exc:
            span.set_attribute("error", True)
            span.set_attribute("error.codigo", exc.codigo)
            if exc.transaccion_id:
                span.set_attribute("transaccion_id", exc.transaccion_id)
            span.record_exception(exc)
            span.set_status(Status(StatusCode.ERROR, str(exc)))
            logger.error(
                "pedido_rechazado",
                extra={
                    "context": {
                        "pedido_id": pedido_id,
                        "cliente_id": payload.cliente_id,
                        "monto": payload.monto,
                        "transaccion_id": exc.transaccion_id,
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
                    "pedido_id": pedido_id,
                    "transaccion_id": exc.transaccion_id,
                },
            ) from exc

        except Exception as exc:  # noqa: BLE001 - red de seguridad
            span.set_attribute("error", True)
            span.record_exception(exc)
            span.set_status(Status(StatusCode.ERROR, str(exc)))
            logger.error(
                "error_inesperado_en_pedido",
                extra={
                    "context": {
                        "pedido_id": pedido_id,
                        "cliente_id": payload.cliente_id,
                        "monto": payload.monto,
                        "escenario": payload.escenario,
                        "duracion_ms": duracion_ms,
                        "codigo_error": "ERROR_INTERNO",
                    }
                },
                exc_info=True,
            )
            raise HTTPException(
                status_code=500,
                detail={
                    "codigo": "ERROR_INTERNO",
                    "mensaje": "Error interno al procesar el pedido",
                    "pedido_id": pedido_id,
                },
            ) from exc
