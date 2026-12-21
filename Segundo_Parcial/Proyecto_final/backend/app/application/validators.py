"""Validaciones de negocio de una transferencia.

# [SOLID - S] Responsabilidad única: concentrar las reglas de validez.
# El router valida el *formato* (Pydantic), el validador valida el *negocio*
# (misma cuenta, moneda, monto, saldo) y el repositorio valida la *integridad*
# (CHECK saldo >= 0 en PostgreSQL).
"""

from __future__ import annotations

from decimal import Decimal

from app.domain.entities import Cuenta, cuantizar
from app.domain.exceptions import (
    MismaCuentaError,
    MonedaIncompatibleError,
    MontoInvalidoError,
    SaldoInsuficienteError,
)


# [SOLID - S] Única responsabilidad: concentrar las reglas de negocio de validez.
class ValidadorTransferencia:
    # [ACID - C] Consistencia de negocio antes de abrir la transacción.
    def validar_solicitud(self, origen: Cuenta, destino: Cuenta, monto: Decimal) -> None:
        if monto <= 0:
            raise MontoInvalidoError("El monto debe ser estrictamente mayor a cero.")
        if monto.as_tuple().exponent < -2:
            raise MontoInvalidoError("El monto admite como máximo dos decimales.")
        if origen.id == destino.id or origen.numero_cuenta == destino.numero_cuenta:
            raise MismaCuentaError()
        if origen.moneda != destino.moneda:
            raise MonedaIncompatibleError(
                f"Origen en {origen.moneda} y destino en {destino.moneda}."
            )

    # [ACID - C] Consistencia bajo lock: se compara contra el saldo real bloqueado.
    def validar_saldo(self, origen: Cuenta, total_debitado: Decimal) -> None:
        saldo = cuantizar(origen.saldo)
        total = cuantizar(total_debitado)
        if saldo < total:
            raise SaldoInsuficienteError(
                f"Saldo disponible {saldo} {origen.moneda}; se requiere {total} {origen.moneda}."
            )
