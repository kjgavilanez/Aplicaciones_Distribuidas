"""Configuracion de OpenTelemetry para enviar trazas al Collector."""

from __future__ import annotations

import os
from typing import Optional

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

SERVICE_NAME = os.getenv("OTEL_SERVICE_NAME", "servicio-pedidos")
_provider: Optional[TracerProvider] = None
_configured = False


def configure_tracing(app) -> TracerProvider:
    """Inicializa el TracerProvider e instrumenta FastAPI y httpx.

    httpx es clave: inyecta automaticamente la cabecera ``traceparent``
    (W3C Trace Context) en la llamada pedidos -> pagos.
    """
    global _provider, _configured
    if _configured and _provider is not None:
        return _provider

    resource = Resource.create(
        {
            "service.name": SERVICE_NAME,
            "service.version": "1.0.0",
            "deployment.environment": os.getenv("DEPLOYMENT_ENVIRONMENT", "demo"),
            "service.namespace": "tienda",
        }
    )

    provider = TracerProvider(resource=resource)
    endpoint = os.getenv(
        "OTEL_EXPORTER_OTLP_ENDPOINT", "http://otel-collector:4317"
    )
    exporter = OTLPSpanExporter(
        endpoint=endpoint,
        insecure=True,
        timeout=10,
    )
    provider.add_span_processor(
        BatchSpanProcessor(
            exporter,
            schedule_delay_millis=1000,
            max_export_batch_size=512,
            export_timeout_millis=10_000,
        )
    )
    trace.set_tracer_provider(provider)

    # Excluye el healthcheck para no contaminar las trazas de negocio.
    FastAPIInstrumentor.instrument_app(app, excluded_urls="health")
    HTTPXClientInstrumentor().instrument()

    _provider = provider
    _configured = True
    return provider


def get_tracer() -> trace.Tracer:
    return trace.get_tracer(SERVICE_NAME)


def force_flush_tracing() -> None:
    if _provider is not None:
        _provider.force_flush(timeout_millis=3000)
