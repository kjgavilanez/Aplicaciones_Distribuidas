"""Infraestructura de persistencia: engine, sesiones e inicialización.

La base de datos es un DETALLE de infraestructura. El dominio no conoce este
módulo; los repositorios lo usan para implementar las interfaces del dominio.
"""

from __future__ import annotations

import logging
import time

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

logger = logging.getLogger("fintech.database")

settings = get_settings()

# [SOLID - D] El motor concreto (PostgreSQL) es un detalle de infraestructura.
engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
    pool_timeout=30,
    future=True,
)

# [ACID - A] Sesiones sin autocommit: la transacción se abre explícitamente.
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    class_=Session,
)


class Base(DeclarativeBase):
    pass


def get_session_factory() -> sessionmaker:
    """Punto de inyección para repositorios (facilita tests con otra BD)."""
    return SessionLocal


# [ACID - D] El esquema y los datos viven en el volumen persistente de Docker.
def inicializar_base_de_datos(max_intentos: int = 20, espera_segundos: float = 2.0) -> None:
    """Crea el esquema y siembra datos de demo de forma idempotente."""
    # Import tardío: los modelos registran sus tablas en Base.metadata y a su
    # vez importan Base desde este módulo (se evita el ciclo de imports).
    from app.infrastructure import models  # noqa: F401
    from app.infrastructure.seed import sembrar_datos_demo

    ultimo_error: Exception | None = None
    for intento in range(1, max_intentos + 1):
        try:
            with engine.connect() as conexion:
                conexion.execute(text("SELECT 1"))
            Base.metadata.create_all(bind=engine)
            sembrar_datos_demo()
            logger.info("Esquema verificado y datos demo disponibles.")
            return
        except Exception as exc:  # noqa: BLE001 - arranque resiliente
            ultimo_error = exc
            logger.warning(
                "Base de datos no disponible (intento %s/%s): %s",
                intento,
                max_intentos,
                exc,
            )
            time.sleep(espera_segundos)

    raise RuntimeError("No fue posible inicializar PostgreSQL.") from ultimo_error


def cerrar_conexiones() -> None:
    engine.dispose()
