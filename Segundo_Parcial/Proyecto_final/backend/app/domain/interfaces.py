"""Interfaces (Protocols) del dominio.

# [SOLID - I] Interfaces segregadas:
#   - ILecturaCuenta: solo consultas de cuentas.
#   - ILecturaMovimiento: solo consultas de movimientos.
#   - IEscrituraMovimiento: solo operaciones de escritura y bloqueo.
# Un servicio de consulta depende de ILecturaCuenta/ILecturaMovimiento y jamás
# ve métodos de escritura. Un servicio de transferencia depende de la lectura
# mínima y de la escritura.
#
# # [SOLID - D] Estas abstracciones viven en el dominio y son propiedad del
# negocio; PostgreSQL, Keycloak y OpenTelemetry son detalles reemplazables.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from contextlib import AbstractContextManager
from decimal import Decimal
from typing import Protocol, runtime_checkable

from app.domain.entities import Cuenta, Movimiento, MovimientoNuevo, UsuarioAutenticado


# [SOLID - I] Solo lectura de cuentas: quien la use no puede escribir.
@runtime_checkable
class ILecturaCuenta(Protocol):
    def obtener_por_usuario(self, username: str) -> Cuenta:
        """Devuelve la cuenta del usuario autenticado o lanza CuentaNoEncontradaError."""

    def obtener_por_numero(self, numero_cuenta: str) -> Cuenta:
        """Devuelve la cuenta por su número o lanza CuentaNoEncontradaError."""

    def obtener_por_id(self, cuenta_id: int) -> Cuenta:
        ...


# [SOLID - I] Solo lectura de movimientos, separada de la escritura.
@runtime_checkable
class ILecturaMovimiento(Protocol):
    def listar_por_usuario(self, username: str, limite: int = 20) -> Sequence[Movimiento]:
        """Historial descendente (más reciente primero)."""


# [SOLID - I] Solo escritura/bloqueo: interfaz segregada de las lecturas.
# [ACID - A/I] `transaccion()` y `bloquear_cuentas()` son el contrato ACID.
@runtime_checkable
class IEscrituraMovimiento(Protocol):
    def transaccion(self) -> AbstractContextManager[None]:
        """Abre una transacción atómica (BEGIN ... COMMIT/ROLLBACK)."""

    def bloquear_cuentas(self, cuenta_ids: Sequence[int]) -> Mapping[int, Cuenta]:
        """SELECT ... FOR UPDATE ordenado por id para evitar deadlocks."""

    def actualizar_saldo(self, cuenta_id: int, nuevo_saldo: Decimal) -> None:
        ...

    def registrar_movimiento(self, movimiento: MovimientoNuevo) -> Movimiento:
        ...


# [SOLID - D] Abstracción de identidad: Keycloak es un detalle reemplazable.
# [AUTENTICACIÓN] El backend valida el JWT a través de esta interfaz.
@runtime_checkable
class IValidadorToken(Protocol):
    def validar(self, token: str) -> UsuarioAutenticado:
        """Valida firma, expiración, emisor y audiencia del JWT."""
