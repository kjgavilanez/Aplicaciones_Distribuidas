"""Logging estructurado en JSON con envío asíncrono a Grafana Loki.

# Pilar de Observabilidad 1/3: LOGS.
Cada línea incluye `trace_id`/`span_id` para correlacionar con Tempo.
El handler de Loki usa una cola en memoria y un hilo daemon: escribir logs
nunca bloquea el request ni rompe la API si Loki está caído.
"""

from __future__ import annotations

import json
import logging
import queue
import sys
import threading
from datetime import datetime, timezone
from typing import Any

import requests

from app.config import Settings
from app.infrastructure.telemetry import trace_id_actual

_CAMPOS_EXTRA = (
    "method",
    "path",
    "status_code",
    "duration_ms",
    "client_ip",
    "usuario",
    "folio",
    "tipo_transferencia",
)


# [OBSERVABILIDAD - LOGS] Formato JSON estructurado para stdout y Loki.
class JsonFormatter(logging.Formatter):
    def __init__(self, service: str, environment: str) -> None:
        super().__init__()
        self.service = service
        self.environment = environment

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "service": self.service,
            "environment": self.environment,
            "message": record.getMessage(),
        }
        # [OBSERVABILIDAD - CORRELACIÓN] trace_id/span_id enlazan el log con la traza.
        trace_id, span_id = trace_id_actual()
        if trace_id:
            payload["trace_id"] = trace_id
            payload["span_id"] = span_id
        for campo in _CAMPOS_EXTRA:
            valor = getattr(record, campo, None)
            if valor is not None:
                payload[campo] = valor
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


# [OBSERVABILIDAD - LOGS] Envío asíncrono a Loki: si falla, no bloquea la API.
class LokiHandler(logging.Handler):
    """Envía logs a `/loki/api/v1/push` agrupados por `level`."""

    def __init__(self, url: str, service: str, environment: str) -> None:
        super().__init__()
        self.url = url
        self.service = service
        self.environment = environment
        self._cola: queue.Queue = queue.Queue(maxsize=5000)
        self._hilo = threading.Thread(target=self._trabajar, name="loki-log-shipper", daemon=True)
        self._hilo.start()
        self._error_reportado = False

    def emit(self, record: logging.LogRecord) -> None:
        try:
            linea = self.format(record)
            self._cola.put_nowait((int(record.created * 1_000_000_000), record.levelname, linea))
        except Exception:  # noqa: BLE001 - logging nunca debe romper la app
            self.handleError(record)

    def _trabajar(self) -> None:
        sesion = requests.Session()
        while True:
            primero = self._cola.get()
            lote = [primero]
            while len(lote) < 100:
                try:
                    lote.append(self._cola.get_nowait())
                except queue.Empty:
                    break

            # Loki exige timestamps ascendentes y streams de baja cardinalidad.
            streams: dict[str, dict[str, Any]] = {}
            for timestamp, nivel, linea in sorted(lote, key=lambda item: item[0]):
                clave = nivel
                stream = streams.setdefault(
                    clave,
                    {
                        "stream": {
                            "service": self.service,
                            "environment": self.environment,
                            "level": clave,
                        },
                        "values": [],
                    },
                )
                stream["values"].append([str(timestamp), linea])

            try:
                respuesta = sesion.post(
                    self.url,
                    json={"streams": list(streams.values())},
                    timeout=3,
                    headers={"Content-Type": "application/json"},
                )
                if respuesta.status_code >= 300 and not self._error_reportado:
                    print(f"[loki] respuesta inesperada: {respuesta.status_code}", file=sys.stderr)
                    self._error_reportado = True
            except requests.RequestException:
                if not self._error_reportado:
                    print("[loki] no disponible; los logs siguen en stdout", file=sys.stderr)
                    self._error_reportado = True


# [OBSERVABILIDAD - LOGS] Configura stdout JSON + shipper a Loki.
def configurar_logging(settings: Settings) -> None:
    nivel = getattr(logging, settings.log_level.upper(), logging.INFO)
    formatter = JsonFormatter(
        service=settings.otel_service_name, environment=settings.environment
    )

    consola = logging.StreamHandler(sys.stdout)
    consola.setFormatter(formatter)

    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(nivel)
    root.addHandler(consola)

    if settings.loki_enabled:
        loki = LokiHandler(
            url=settings.loki_url,
            service=settings.otel_service_name,
            environment=settings.environment,
        )
        loki.setFormatter(formatter)
        loki.setLevel(nivel)
        root.addHandler(loki)

    # Uvicorn propaga al root para salir en JSON una sola vez.
    for nombre in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(nombre)
        logger.handlers.clear()
        logger.propagate = True
        logger.setLevel(logging.WARNING if nombre == "uvicorn.access" else nivel)

    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    logging.getLogger("opentelemetry").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
