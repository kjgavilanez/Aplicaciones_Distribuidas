"""Caso de uso: transferir dinero entre cuentas de forma atómica.

# [SOLID - D] Inversión de dependencias:
# Este servicio NO importa SQLAlchemy, psycopg, FastAPI ni Keycloak. Recibe
# ILecturaCuenta, IEscrituraMovimiento, EstrategiaTransferencia y
# ComprobanteTransaccion como abstracciones inyectadas por el composition root
# (app/presentation/dependencies.py usando Depends()).

# [SOLID - S] Orquesta el caso de uso; delega validación, cálculo de comisión,
# persistencia y emisión de comprobante a colaboradores especializados.
"""

from __future__ import annotations

import logging
import uuid
from decimal import Decimal

from app.application.validators import ValidadorTransferencia
from app.domain.comprobantes import ComprobanteTransaccion
from app.domain.entities import (
    ComandoTransferencia,
    DatosComprobante,
    MovimientoNuevo,
    TipoMovimiento,
    cuantizar,
)
from app.domain.exceptions import FalloTransaccionError
from app.domain.interfaces import IEscrituraMovimiento, ILecturaCuenta
from app.domain.strategies import EstrategiaTransferencia

logger = logging.getLogger("fintech.transferencias")


# [SOLID - S] Única responsabilidad: orquestar el caso de uso de transferencia.
class TransferenciaService:
    # [SOLID - D] Recibe abstracciones; no importa SQLAlchemy, Keycloak ni FastAPI.
    def __init__(
        self,
        lectura_cuentas: ILecturaCuenta,
        escritura_movimientos: IEscrituraMovimiento,
        estrategia: EstrategiaTransferencia,
        comprobante: ComprobanteTransaccion,
        validador: ValidadorTransferencia,
    ) -> None:
        self._lectura = lectura_cuentas
        self._escritura = escritura_movimientos
        self._estrategia = estrategia
        self._comprobante = comprobante
        self._validador = validador

    def transferir(self, comando: ComandoTransferencia) -> dict:
        # 1) Lecturas iniciales (sin lock) para resolver identidades.
        origen = self._lectura.obtener_por_usuario(comando.username)
        destino = self._lectura.obtener_por_numero(comando.cuenta_destino)

        # 2) Reglas de negocio antes de tocar la base de datos.
        monto = cuantizar(comando.monto)
        self._validador.validar_solicitud(origen, destino, monto)

        # [SOLID - O] Estrategia inyectada: aquí no hay ningún `if tipo == ...`.
        comision = self._estrategia.calcular_comision(monto)
        total_debitado = cuantizar(monto + comision)

        folio = f"TRX-{uuid.uuid4().hex[:10].upper()}"
        referencia = str(uuid.uuid4())

        # 3) Bloque ACID. El repositorio ejecuta:
    
        # Cualquier excepción dentro del bloque revierte TODAS las escrituras.
        # [ACID - A] Inicio de la transacción: todo lo que sigue es atómico.
        with self._escritura.transaccion():
            # [ACID - I] SELECT ... FOR UPDATE ORDER BY id: aislamiento y anti-deadlock.
            bloqueadas = self._escritura.bloquear_cuentas([origen.id, destino.id])
            origen_bloqueado = bloqueadas[origen.id]
            destino_bloqueado = bloqueadas[destino.id]

            # [ACID - C] El saldo se revalida con la fila bloqueada, no con la lectura previa.
            self._validador.validar_saldo(origen_bloqueado, total_debitado)

            saldo_origen_final = cuantizar(origen_bloqueado.saldo - total_debitado)
            saldo_destino_final = cuantizar(destino_bloqueado.saldo + monto)

            # [ACID - A] Débito al origen dentro de la transacción (aún sin COMMIT).
            self._escritura.actualizar_saldo(origen_bloqueado.id, saldo_origen_final)
            self._escritura.registrar_movimiento(
                MovimientoNuevo(
                    cuenta_id=origen_bloqueado.id,
                    tipo=TipoMovimiento.DEBITO,
                    monto=monto,
                    saldo_resultante=saldo_origen_final,
                    descripcion=_descripcion_origen(destino_bloqueado, comando, comision),
                    referencia=referencia,
                )
            )

            # [ACID - A] Punto de fallo inducido: al lanzar aquí, PostgreSQL
            # revierte el débito y los movimientos ya escritos (ROLLBACK).
            if comando.simular_fallo_destino:
                logger.warning(
                    "Simulando fallo en cuenta destino. folio=%s origen=%s destino=%s total=%s",
                    folio,
                    origen_bloqueado.numero_cuenta,
                    destino_bloqueado.numero_cuenta,
                    total_debitado,
                )
                raise FalloTransaccionError(
                    "Se debitó la cuenta origen y se lanzó una excepción antes de "
                    "acreditar el destino. PostgreSQL ejecutará ROLLBACK."
                )

            # Crédito al destino + movimiento contable.
            self._escritura.actualizar_saldo(destino_bloqueado.id, saldo_destino_final)
            self._escritura.registrar_movimiento(
                MovimientoNuevo(
                    cuenta_id=destino_bloqueado.id,
                    tipo=TipoMovimiento.CREDITO,
                    monto=monto,
                    saldo_resultante=saldo_destino_final,
                    descripcion=_descripcion_destino(origen_bloqueado, comando),
                    referencia=referencia,
                )
            )

            # [SOLID - L] Liskov: no importa si _comprobante es Digital o
            # Contable; ambos cumplen el contrato `emitir()` de la clase base.
            comprobante = self._comprobante.emitir(
                DatosComprobante(
                    folio=folio,
                    referencia=referencia,
                    fecha=DatosComprobante.ahora(),
                    tipo_transferencia=self._estrategia.tipo,
                    formato=self._comprobante.formato,
                    origen_numero=origen_bloqueado.numero_cuenta,
                    origen_titular=origen_bloqueado.propietario_nombre,
                    destino_numero=destino_bloqueado.numero_cuenta,
                    destino_titular=destino_bloqueado.propietario_nombre,
                    monto=monto,
                    comision=comision,
                    total_debitado=total_debitado,
                    moneda=origen_bloqueado.moneda,
                    saldo_origen_resultante=saldo_origen_final,
                    descripcion=comando.descripcion.strip(),
                )
            )

        # [OBSERVABILIDAD - LOGS] Evento de negocio; el formatter agrega trace_id.
        logger.info(
            "Transferencia completada folio=%s origen=%s destino=%s monto=%s comision=%s",
            folio,
            origen_bloqueado.numero_cuenta,
            destino_bloqueado.numero_cuenta,
            monto,
            comision,
        )
        return comprobante


def _descripcion_origen(destino, comando: ComandoTransferencia, comision: Decimal) -> str:
    base = comando.descripcion.strip() or "Transferencia"
    extra = f" | comisión {comision:.2f}" if comision > 0 else ""
    return f"{base} a {destino.numero_cuenta}{extra}"


def _descripcion_destino(origen, comando: ComandoTransferencia) -> str:
    base = comando.descripcion.strip() or "Transferencia"
    return f"{base} de {origen.numero_cuenta}"
