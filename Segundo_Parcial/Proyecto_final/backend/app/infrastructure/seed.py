"""Datos iniciales de la demo (idempotente y seguro ante reinicios).

Los usuarios viven en Keycloak (`usuario1`, `usuario2`); aquí se crean sus
cuentas y saldos iniciales. La relación se hace por `preferred_username`.
"""

from __future__ import annotations

import logging
from decimal import Decimal

from sqlalchemy import func, select, text

from app.infrastructure.database import SessionLocal
from app.infrastructure.models import CuentaModel, MovimientoModel

logger = logging.getLogger("fintech.seed")

CUENTAS_DEMO = [
    {
        "numero_cuenta": "ESPE-0001",
        "propietario_username": "usuario1",
        "propietario_nombre": "Ana Torres",
        "saldo": Decimal("1000.00"),
        "moneda": "USD",
    },
    {
        "numero_cuenta": "ESPE-0002",
        "propietario_username": "usuario2",
        "propietario_nombre": "Luis Vega",
        "saldo": Decimal("750.00"),
        "moneda": "USD",
    },
]

CLAVE_LOCK = 774411


def sembrar_datos_demo() -> None:
    with SessionLocal() as sesion:
        with sesion.begin():
            # Lock transaccional: si dos réplicas del backend arrancan a la vez,
            # solo una siembra; la otra espera y encuentra los datos creados.
            sesion.execute(text("SELECT pg_advisory_xact_lock(:clave)"), {"clave": CLAVE_LOCK})

            existentes = sesion.scalar(select(func.count()).select_from(CuentaModel)) or 0
            if existentes > 0:
                logger.info("Seed omitido: ya existen %s cuentas.", existentes)
                return

            for datos in CUENTAS_DEMO:
                cuenta = CuentaModel(**datos)
                sesion.add(cuenta)
                sesion.flush()
                sesion.add(
                    MovimientoModel(
                        cuenta_id=cuenta.id,
                        tipo="CREDITO",
                        monto=datos["saldo"],
                        saldo_resultante=datos["saldo"],
                        descripcion="Saldo inicial de apertura",
                        referencia=f"APERTURA-{cuenta.numero_cuenta}",
                    )
                )
            logger.info("Cuentas demo sembradas: %s", [c["numero_cuenta"] for c in CUENTAS_DEMO])
