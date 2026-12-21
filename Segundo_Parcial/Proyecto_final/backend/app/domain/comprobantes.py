"""Jerarquía de comprobantes de transacción.

# [SOLID - L] Sustitución de Liskov:
# `ComprobanteDigital` y `ComprobanteContable` respetan exactamente el mismo
# contrato que `ComprobanteTransaccion`. TransferenciaService recibe una
# instancia de la base y la usa igual; cambiar el formato nunca altera el
# flujo de negocio ni obliga a condicionales en el servicio.

# [SOLID - S] Un comprobante solo sabe representar/emitir un documento.
# No calcula comisiones, no valida saldos y no persiste nada.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from decimal import Decimal
from typing import Any, Final

from app.domain.entities import DatosComprobante, FormatoComprobante

ASIENTO_CAJA: Final[str] = "1101 - Bancos"
ASIENTO_INGRESOS: Final[str] = "4101 - Ingresos por comisiones"
ASIENTO_OBLIGACIONES: Final[str] = "2101 - Obligaciones con el público"


# [SOLID - L] Contrato base que ambas implementaciones deben respetar.
class ComprobanteTransaccion(ABC):
    """Contrato de emisión de comprobantes (intercambiable en tiempo de ejecución)."""

    formato: FormatoComprobante

    # [SOLID - L] Template method: mismo contrato para digital y contable.
    def emitir(self, datos: DatosComprobante) -> dict[str, Any]:
        """Template method: arma el núcleo común y delega la composición."""
        base: dict[str, Any] = {
            "folio": datos.folio,
            "referencia": datos.referencia,
            "fecha": datos.fecha,
            "tipo_transferencia": datos.tipo_transferencia.value,
            "formato": self.formato.value,
            "estado": "COMPLETADO",
            "cuenta_origen": {
                "numero_cuenta": datos.origen_numero,
                "titular": datos.origen_titular,
            },
            "cuenta_destino": {
                "numero_cuenta": datos.destino_numero,
                "titular": datos.destino_titular,
            },
            "monto": datos.monto,
            "comision": datos.comision,
            "total_debitado": datos.total_debitado,
            "moneda": datos.moneda,
            "saldo_origen_resultante": datos.saldo_origen_resultante,
            "descripcion": datos.descripcion,
        }
        return self._componer(base, datos)

    @abstractmethod
    def _componer(
        self, base: dict[str, Any], datos: DatosComprobante
    ) -> dict[str, Any]:
        """Agrega los campos propios del formato sin romper el contrato."""


# [SOLID - L] Sustituible por la base sin romper TransferenciaService.
class ComprobanteDigital(ComprobanteTransaccion):
    """Comprobante orientado al cliente final."""

    formato = FormatoComprobante.DIGITAL

    def _componer(
        self, base: dict[str, Any], datos: DatosComprobante
    ) -> dict[str, Any]:
        base.update(
            {
                "leyenda": "Comprobante digital generado por NovaPay. Conserve este folio.",
                "canal": "WEB",
                "asientos": [],
            }
        )
        return base


# [SOLID - L] Misma entrada/salida que la base: intercambiable en runtime.
class ComprobanteContable(ComprobanteTransaccion):
    """Comprobante con asientos contables de partida doble."""

    formato = FormatoComprobante.CONTABLE

    def _componer(
        self, base: dict[str, Any], datos: DatosComprobante
    ) -> dict[str, Any]:
        # Partida doble simplificada: se debita el banco por el total que sale
        # de la cuenta origen y se acredita la obligación con el destinatario.
        asientos = [
            {"cuenta": ASIENTO_CAJA, "debe": _dec(datos.total_debitado), "haber": _dec(0)},
            {"cuenta": ASIENTO_OBLIGACIONES, "debe": _dec(0), "haber": _dec(datos.monto)},
            {"cuenta": ASIENTO_INGRESOS, "debe": _dec(0), "haber": _dec(datos.comision)},
        ]
        base.update(
            {
                "leyenda": "Comprobante contable con asientos de partida doble.",
                "canal": "CONTABILIDAD",
                "asientos": asientos,
                "total_debe": _dec(datos.total_debitado),
                "total_haber": _dec(datos.monto + datos.comision),
            }
        )
        return base


def _dec(valor: Decimal | int) -> str:
    """Serializa importes como cadena para no perder precisión en JSON."""
    return f"{Decimal(valor):.2f}"
