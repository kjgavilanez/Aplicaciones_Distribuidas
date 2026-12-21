"""OpenTelemetry: trazas (Tempo) + helpers de correlación.

# Pilar de Observabilidad 3/3: TRAZAS.
FastAPI y SQLAlchemy se instrumentan automáticamente; el router de
transferencias agrega además un span de negocio (`transferencia.ejecutar`).
Los spans viajan al OpenTelemetry Collector por OTLP/HTTP y de ahí a Tempo.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.resources import DEPLOYMENT_ENVIRONMENT, SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Status, StatusCode

from app.config import Settings

logger = logging.getLogger("fintech.telemetry")


# [TELEMETRÍA] Configura el SDK de OpenTelemetry y el exportador OTLP.
def configurar_telemetria(app: FastAPI, settings: Settings, engine) -> None:
    if not settings.otel_enabled:
        logger.info("OpenTelemetry deshabilitado por configuración.")
        return

    # [TELEMETRÍA] service.name permite encontrar el servicio en Tempo/Grafana.
    resource = Resource.create(
        {
            SERVICE_NAME: settings.otel_service_name,
            DEPLOYMENT_ENVIRONMENT: settings.environment,
            "service.version": settings.app_version,
        }
    )
    provider = TracerProvider(resource=resource)
    # [TELEMETRÍA] Las trazas viajan por OTLP al Collector y de ahí a Tempo.
    exporter = OTLPSpanExporter(endpoint=settings.otel_exporter_endpoint, timeout=5)
    provider.add_span_processor(
        BatchSpanProcessor(
            exporter,
            max_queue_size=2048,
            schedule_delay_millis=2000,
            max_export_batch_size=512,
        )
    )
    trace.set_tracer_provider(provider)

    # [TELEMETRÍA] Spans automáticos por cada request HTTP.
    FastAPIInstrumentor.instrument_app(
        app,
        excluded_urls="metrics,health,health/live",
    )
    # [TELEMETRÍA] Spans automáticos de cada consulta SQL (SELECT/UPDATE/INSERT).
    SQLAlchemyInstrumentor().instrument(engine=engine, enable_commenter=True)
    logger.info("OpenTelemetry configurado -> %s", settings.otel_exporter_endpoint)


# [OBSERVABILIDAD - CORRELACIÓN] Expone el trace_id para logs y respuestas HTTP.
def trace_id_actual() -> tuple[str | None, str | None]:
    contexto = trace.get_current_span().get_span_context()
    if not contexto.is_valid:
        return None, None
    return format(contexto.trace_id, "032x"), format(contexto.span_id, "016x")


# [TELEMETRÍA] Marca el span en ERROR y adjunta la excepción para Tempo.
def registrar_excepcion_en_span(exc: BaseException) -> None:
    span = trace.get_current_span()
    if span.is_recording():
        span.record_exception(exc)
        span.set_status(Status(StatusCode.ERROR, str(exc)))
