"""Caso de uso de consulta de cuentas y movimientos.

# [SOLID - I] Este servicio solo depende de las interfaces de LECTURA.
# No conoce IEscrituraMovimiento ni puede, por diseño, modificar saldos.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.domain.entities import Cuenta, Movimiento
from app.domain.interfaces import ILecturaCuenta, ILecturaMovimiento


# [SOLID - I] Solo recibe interfaces de lectura: no puede escribir saldos.
class ConsultaService:
    # [SOLID - D] Depende de abstracciones de lectura, no del repositorio concreto.
    def __init__(
        self,
        lectura_cuentas: ILecturaCuenta,
        lectura_movimientos: ILecturaMovimiento,
    ) -> None:
        self._cuentas = lectura_cuentas
        self._movimientos = lectura_movimientos

    def obtener_cuenta(self, username: str) -> Cuenta:
        return self._cuentas.obtener_por_usuario(username)

    def listar_movimientos(self, username: str, limite: int = 20) -> Sequence[Movimiento]:
        # Garantiza 404 coherente aunque el usuario no tenga cuenta.
        self._cuentas.obtener_por_usuario(username)
        return self._movimientos.listar_por_usuario(username, limite)
