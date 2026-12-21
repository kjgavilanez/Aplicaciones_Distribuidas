"""Entidades y objetos de valor del dominio financiero.

# [SOLID - S] Las entidades no saben persistirse ni serializarse a HTTP.
Son dataclasses puras con reglas elementales (cuantización monetaria).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from enum import Enum

CENTAVOS = Decimal("0.01")


def cuantizar(valor: Decimal) -> Decimal:
    """Redondea a 2 decimales con la regla financiera habitual."""
    return Decimal(valor).quantize(CENTAVOS, rounding=ROUND_HALF_UP)


class TipoTransferencia(str, Enum):
    INTERNA = "INTERNA"
    INTERBANCARIA = "INTERBANCARIA"


class FormatoComprobante(str, Enum):
    DIGITAL = "digital"
    CONTABLE = "contable"


class TipoMovimiento(str, Enum):
    CREDITO = "CREDITO"
    DEBITO = "DEBITO"


# [SOLID - S] Entidad pura: datos y reglas; sin ORM, SQL ni HTTP.
@dataclass(frozen=True, slots=True)
class Cuenta:
    id: int
    numero_cuenta: str
    propietario_username: str
    propietario_nombre: str
    saldo: Decimal
    moneda: str
    creado_en: datetime | None = None


@dataclass(frozen=True, slots=True)
class Movimiento:
    id: int
    cuenta_id: int
    tipo: TipoMovimiento
    monto: Decimal
    saldo_resultante: Decimal
    descripcion: str
    referencia: str
    creado_en: datetime


@dataclass(frozen=True, slots=True)
class MovimientoNuevo:
    """Intención de escritura que el repositorio convierte en fila."""

    cuenta_id: int
    tipo: TipoMovimiento
    monto: Decimal
    saldo_resultante: Decimal
    descripcion: str
    referencia: str


# [AUTENTICACIÓN] Usuario ya validado; el dominio no conoce Keycloak.
@dataclass(frozen=True, slots=True)
class UsuarioAutenticado:
    username: str
    email: str | None = None
    nombre: str | None = None
    roles: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class ComandoTransferencia:
    """DTO de entrada del caso de uso. No es un esquema HTTP."""

    username: str
    cuenta_destino: str
    monto: Decimal
    descripcion: str = ""
    simular_fallo_destino: bool = False


@dataclass(frozen=True, slots=True)
class DatosComprobante:
    """Información consolidada que recibe un comprobante para emitirse."""

    folio: str
    referencia: str
    fecha: datetime
    tipo_transferencia: TipoTransferencia
    formato: FormatoComprobante
    origen_numero: str
    origen_titular: str
    destino_numero: str
    destino_titular: str
    monto: Decimal
    comision: Decimal
    total_debitado: Decimal
    moneda: str
    saldo_origen_resultante: Decimal
    descripcion: str

    @staticmethod
    def ahora() -> datetime:
        return datetime.now(timezone.utc)
