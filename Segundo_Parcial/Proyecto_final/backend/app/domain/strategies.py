"""Estrategias de comisión de transferencias.

# [SOLID - O] Principio Abierto/Cerrado:
# TransferenciaService no contiene ningún `if tipo == ...`. Solo invoca
# `estrategia.calcular_comision(monto)`. Para agregar, por ejemplo, una
# transferencia internacional con tarifa fija + porcentaje, basta con crear
# otra subclase y registrarla en el catálogo; el servicio no se modifica.

# [SOLID - D] El servicio depende de la clase abstracta EstrategiaTransferencia,
# no de las implementaciones concretas.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from decimal import Decimal

from app.domain.entities import TipoTransferencia, cuantizar


# [SOLID - O] Contrato cerrado a modificación y abierto a nuevas estrategias.
class EstrategiaTransferencia(ABC):
    """Contrato común para el cálculo del costo de una transferencia."""

    tipo: TipoTransferencia
    nombre: str

    @abstractmethod
    def calcular_comision(self, monto: Decimal) -> Decimal:
        """Devuelve la comisión en la moneda de la cuenta (2 decimales)."""

    def calcular_total_debitado(self, monto: Decimal) -> Decimal:
        """Monto + comisión. Comportamiento compartido (template method)."""
        return cuantizar(Decimal(monto) + self.calcular_comision(monto))


# [SOLID - O] Nueva variante = nueva subclase; el servicio no se modifica.
class TransferenciaInterna(EstrategiaTransferencia):
    """Transferencia entre cuentas del mismo banco: sin costo."""

    tipo = TipoTransferencia.INTERNA
    nombre = "Transferencia interna"

    def calcular_comision(self, monto: Decimal) -> Decimal:
        return Decimal("0.00")


# [SOLID - O] Otra implementación del mismo contrato, sin tocar el servicio.
class TransferenciaInterbancaria(EstrategiaTransferencia):
    """Transferencia a otro banco: 1.5% + USD 0.50 fijos."""

    tipo = TipoTransferencia.INTERBANCARIA
    nombre = "Transferencia interbancaria"
    PORCENTAJE = Decimal("0.015")
    FIJO = Decimal("0.50")

    def calcular_comision(self, monto: Decimal) -> Decimal:
        comision = (Decimal(monto) * self.PORCENTAJE) + self.FIJO
        return cuantizar(comision)


# [SOLID - O] Único punto que se toca al registrar una estrategia nueva.
CATALOGO_ESTRATEGIAS: dict[TipoTransferencia, type[EstrategiaTransferencia]] = {
    TipoTransferencia.INTERNA: TransferenciaInterna,
    TipoTransferencia.INTERBANCARIA: TransferenciaInterbancaria,
}


# [SOLID - D] Devuelve la abstracción `EstrategiaTransferencia`, no la clase concreta.
def obtener_estrategia(tipo: TipoTransferencia) -> EstrategiaTransferencia:
    from app.domain.exceptions import EstrategiaNoSoportadaError

    clase = CATALOGO_ESTRATEGIAS.get(tipo)
    if clase is None:
        raise EstrategiaNoSoportadaError(f"No existe estrategia para el tipo {tipo}.")
    return clase()
