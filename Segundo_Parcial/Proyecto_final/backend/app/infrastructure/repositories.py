"""Repositorios PostgreSQL (implementaciones de las interfaces del dominio).

# [SOLID - S] Cada repositorio tiene una única responsabilidad de persistencia.
# [SOLID - L] Cualquier implementación de ILecturaCuenta puede sustituir a esta
#             sin que ConsultaService/TransferenciaService se enteren.
# [SOLID - D] El dominio define el contrato; esta clase es un detalle.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from contextlib import contextmanager
from decimal import Decimal
from typing import Any, Iterator

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.domain.entities import Cuenta, Movimiento, MovimientoNuevo, TipoMovimiento
from app.domain.exceptions import CuentaNoEncontradaError, SaldoInsuficienteError
from app.infrastructure.models import CuentaModel, MovimientoModel


def _a_cuenta(modelo: CuentaModel) -> Cuenta:
    return Cuenta(
        id=modelo.id,
        numero_cuenta=modelo.numero_cuenta,
        propietario_username=modelo.propietario_username,
        propietario_nombre=modelo.propietario_nombre,
        saldo=Decimal(modelo.saldo),
        moneda=modelo.moneda,
        creado_en=modelo.creado_en,
    )


def _a_movimiento(modelo: MovimientoModel) -> Movimiento:
    return Movimiento(
        id=modelo.id,
        cuenta_id=modelo.cuenta_id,
        tipo=TipoMovimiento(modelo.tipo),
        monto=Decimal(modelo.monto),
        saldo_resultante=Decimal(modelo.saldo_resultante),
        descripcion=modelo.descripcion,
        referencia=modelo.referencia,
        creado_en=modelo.creado_en,
    )


# [SOLID - L/I] Implementa las interfaces de lectura; es sustituible por otra.
class SqlAlchemyCuentaQueryRepository:
    """Implementa ILecturaCuenta + ILecturaMovimiento con sesiones de corta vida."""

    def __init__(self, session_factory: sessionmaker) -> None:
        self._session_factory = session_factory

    def _buscar_cuenta(self, criterio: Any) -> Cuenta:
        with self._session_factory() as sesion:
            modelo = sesion.scalar(select(CuentaModel).where(criterio))
            if modelo is None:
                raise CuentaNoEncontradaError("No existe una cuenta con los datos indicados.")
            return _a_cuenta(modelo)

    def obtener_por_usuario(self, username: str) -> Cuenta:
        return self._buscar_cuenta(CuentaModel.propietario_username == username)

    def obtener_por_numero(self, numero_cuenta: str) -> Cuenta:
        return self._buscar_cuenta(
            CuentaModel.numero_cuenta == numero_cuenta.strip().upper()
        )

    def obtener_por_id(self, cuenta_id: int) -> Cuenta:
        return self._buscar_cuenta(CuentaModel.id == cuenta_id)

    def listar_por_usuario(self, username: str, limite: int = 20) -> Sequence[Movimiento]:
        with self._session_factory() as sesion:
            stmt = (
                select(MovimientoModel)
                .join(CuentaModel, MovimientoModel.cuenta_id == CuentaModel.id)
                .where(CuentaModel.propietario_username == username)
                .order_by(MovimientoModel.creado_en.desc(), MovimientoModel.id.desc())
                .limit(limite)
            )
            return [_a_movimiento(m) for m in sesion.scalars(stmt).all()]


# [SOLID - S] Única responsabilidad: escritura y control de la transacción.
class SqlAlchemyMovimientoCommandRepository:
    """Implementa IEscrituraMovimiento: transacción, bloqueo y escrituras."""

    def __init__(self, session_factory: sessionmaker) -> None:
        self._session_factory = session_factory
        self._sesion_activa = None

    # [ACID - A] Frontera transaccional: un único COMMIT/ROLLBACK para todo.
    @contextmanager
    def transaccion(self) -> Iterator[None]:
        """Bloque ACID explícito: `with db.begin():` sobre PostgreSQL.

        Al salir sin excepción -> COMMIT. Si algo falla -> ROLLBACK automático
        del driver/SQLAlchemy, incluidos los INSERT/UPDATE ya ejecutados.
        """
        if self._sesion_activa is not None:
            raise RuntimeError("Ya existe una transacción abierta en este repositorio.")

        sesion = self._session_factory()
        self._sesion_activa = sesion
        db = sesion  # alias explícito para evidenciar el bloque `with db.begin()`
        try:
            # [ACID - A] BEGIN al entrar; COMMIT al salir; ROLLBACK si hay excepción.
            with db.begin():
                yield
        finally:
            sesion.close()
            self._sesion_activa = None

    @property
    def _sesion(self):
        if self._sesion_activa is None:
            raise RuntimeError("La operación de escritura requiere una transacción activa.")
        return self._sesion_activa

    # [ACID - I] Bloqueo pesimista de las filas que participan en la operación.
    def bloquear_cuentas(self, cuenta_ids: Sequence[int]) -> Mapping[int, Cuenta]:
        """SELECT ... FOR UPDATE con orden determinista por id.

        Ordenar los locks por `id` evita el deadlock clásico cuando dos
        transferencias simultáneas van en sentidos opuestos (A->B y B->A).
        """
        ids_ordenados = sorted(set(cuenta_ids))
        # [ACID - I] ORDER BY fija un orden global de locks; FOR UPDATE bloquea hasta COMMIT.
        stmt = (
            select(CuentaModel)
            .where(CuentaModel.id.in_(ids_ordenados))
            .order_by(CuentaModel.id)
            .with_for_update()
        )
        filas = self._sesion.scalars(stmt).all()
        if len(filas) != len(ids_ordenados):
            raise CuentaNoEncontradaError("Una de las cuentas participantes ya no existe.")
        return {fila.id: _a_cuenta(fila) for fila in filas}

    # [ACID - C] El flush aplica el UPDATE; el CHECK saldo >= 0 puede rechazarlo.
    def actualizar_saldo(self, cuenta_id: int, nuevo_saldo: Decimal) -> None:
        modelo = self._sesion.get(CuentaModel, cuenta_id)
        if modelo is None:
            raise CuentaNoEncontradaError(f"La cuenta {cuenta_id} no existe.")
        modelo.saldo = nuevo_saldo
        try:
            # flush fuerza el UPDATE dentro del bloque; si el CHECK saldo >= 0
            # falla, PostgreSQL lanza IntegrityError y todo el bloque se revierte.
            self._sesion.flush()
        except IntegrityError as exc:
            raise SaldoInsuficienteError(
                "PostgreSQL rechazó la operación: el saldo resultante sería negativo."
            ) from exc

    # [ACID - A] El movimiento se inserta en la misma transacción que el saldo.
    def registrar_movimiento(self, movimiento: MovimientoNuevo) -> Movimiento:
        modelo = MovimientoModel(
            cuenta_id=movimiento.cuenta_id,
            tipo=movimiento.tipo.value,
            monto=movimiento.monto,
            saldo_resultante=movimiento.saldo_resultante,
            descripcion=movimiento.descripcion,
            referencia=movimiento.referencia,
        )
        self._sesion.add(modelo)
        self._sesion.flush()
        self._sesion.refresh(modelo)
        return _a_movimiento(modelo)
