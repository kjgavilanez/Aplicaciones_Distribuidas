"""Logging estructurado en JSON con envio asincrono a Grafana Loki.

Cada linea de log incluye:
  - timestamp, level, service, logger, message
  - trace_id y span_id (tomados del span activo de OpenTelemetry)
  - cualquier atributo de contexto enviado con ``extra={"context": {...}}``

El envio a Loki se hace en un hilo aparte para que una caida de Loki
nunca degrade la latencia de los microservicios.
"""

from __future__ import annotations

import atexit
import json
import logging
import os
import queue
import sys
import threading
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple

import httpx
from opentelemetry import trace


def _current_trace_ids() -> Tuple[Optional[str], Optional[str]]:
    """Devuelve (trace_id, span_id) en formato hexadecimal o (None, None)."""
    span_context = trace.get_current_span().get_span_context()
    if not span_context.is_valid:
        return None, None
    return f"{span_context.trace_id:032x}", f"{span_context.span_id:016x}"


class TraceContextFilter(logging.Filter):
    """Inyecta trace_id/span_id en el LogRecord desde el span activo."""

    def filter(self, record: logging.LogRecord) -> bool:
        trace_id, span_id = _current_trace_ids()
        record.trace_id = trace_id
        record.span_id = span_id
        return True


class JsonFormatter(logging.Formatter):
    """Formatea cada registro como una linea JSON compacta."""

    def __init__(self, service_name: str) -> None:
        super().__init__()
        self.service_name = service_name

    def format(self, record: logging.LogRecord) -> str:
        timestamp = (
            datetime.fromtimestamp(record.created, tz=timezone.utc)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z")
        )
        payload: Dict[str, Any] = {
            "timestamp": timestamp,
            "level": record.levelname,
            "service": self.service_name,
            "logger": record.name,
            "message": record.getMessage(),
            "trace_id": getattr(record, "trace_id", None),
            "span_id": getattr(record, "span_id", None),
        }

        context = getattr(record, "context", None)
        if isinstance(context, dict):
            for key, value in context.items():
                payload.setdefault(key, value)

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        return json.dumps(
            payload, ensure_ascii=False, separators=(",", ":"), default=str
        )


class LokiPushHandler(logging.Handler):
    """Envia logs JSON a la API push de Loki usando una cola en memoria."""

    def __init__(
        self,
        service_name: str,
        loki_url: str,
        timeout: float = 2.0,
        max_queue: int = 5000,
    ) -> None:
        super().__init__()
        self.service_name = service_name
        self.push_url = f"{loki_url.rstrip('/')}/loki/api/v1/push"
        self.timeout = timeout
        self._queue: "queue.Queue[Optional[tuple]]" = queue.Queue(maxsize=max_queue)
        self._client = httpx.Client(timeout=timeout)
        self._closed = False
        self._warned = False
        self._thread = threading.Thread(
            target=self._worker, name="loki-log-shipper", daemon=True
        )
        self._thread.start()

    def emit(self, record: logging.LogRecord) -> None:
        if self._closed:
            return
        try:
            line = self.format(record)
        except Exception:
            return
        try:
            self._queue.put_nowait(
                (
                    record.levelname,
                    int(record.created * 1_000_000_000),
                    line,
                )
            )
        except queue.Full:
            # Si el buffer se llena se descarta el log; stdout sigue funcionando.
            pass

    def _worker(self) -> None:
        while True:
            item = self._queue.get()
            if item is None:
                return

            level, timestamp_ns, line = item
            payload = {
                "streams": [
                    {
                        "stream": {
                            "job": "observabilidad",
                            "service": self.service_name,
                            "level": level,
                        },
                        "values": [[str(timestamp_ns), line]],
                    }
                ]
            }
            try:
                response = self._client.post(self.push_url, json=payload)
                response.raise_for_status()
            except Exception:
                if not self._warned:
                    self._warned = True
                    sys.stderr.write(
                        "[logging] Loki no disponible: los logs siguen por stdout\n"
                    )

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            try:
                self._queue.put(None, timeout=1)
            except queue.Full:
                pass
            self._thread.join(timeout=2)
            self._client.close()
        super().close()


_CONFIGURED = False


def setup_logging(service_name: Optional[str] = None) -> None:
    """Configura el logger raiz con salida JSON a stdout y a Loki."""
    global _CONFIGURED
    if _CONFIGURED:
        return

    service_name = service_name or os.getenv("OTEL_SERVICE_NAME", "servicio")
    level_name = os.getenv("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)

    formatter = JsonFormatter(service_name)
    trace_filter = TraceContextFilter()

    root = logging.getLogger()
    root.setLevel(level)
    for existing in list(root.handlers):
        root.removeHandler(existing)

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(formatter)
    console.addFilter(trace_filter)
    root.addHandler(console)

    loki_url = os.getenv("LOKI_URL", "http://loki:3100")
    loki = LokiPushHandler(service_name=service_name, loki_url=loki_url)
    loki.setFormatter(formatter)
    loki.addFilter(trace_filter)
    root.addHandler(loki)
    atexit.register(loki.close)

    # Evita ruido de librerias que no aporta a la demo.
    for noisy in ("httpx", "httpcore", "opentelemetry", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    # Integra los loggers de Uvicorn al logger raiz para que sus mensajes
    # (incluido el access log) tambien salgan en JSON y viajen a Loki.
    for uvicorn_logger in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uvicorn = logging.getLogger(uvicorn_logger)
        uvicorn.handlers.clear()
        uvicorn.propagate = True

    _CONFIGURED = True
