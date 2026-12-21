"""Modelos ORM (detalle de infraestructura).

# Reglas ACID reflejadas aquí:
#   - Consistencia: CHECK (saldo >= 0) y CHECK (monto > 0).
#   - Durabilidad: viven en el volumen nombrado `novapay_postgres_data`.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.database import Base


# [ACID - C] CHECK (saldo >= 0): PostgreSQL impide saldos negativos.
class CuentaModel(Base):
    __tablename__ = "cuentas"
    __table_args__ = (
        CheckConstraint("saldo >= 0", name="ck_cuenta_saldo_no_negativo"),
        CheckConstraint("length(numero_cuenta) >= 6", name="ck_cuenta_numero_longitud"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    numero_cuenta: Mapped[str] = mapped_column(String(24), unique=True, index=True)
    propietario_username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    propietario_nombre: Mapped[str] = mapped_column(String(120))
    saldo: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    moneda: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    movimientos: Mapped[list["MovimientoModel"]] = relationship(
        back_populates="cuenta", cascade="all, delete-orphan"
    )


# [ACID - C] CHECK (monto > 0): no existen movimientos en cero o negativos.
class MovimientoModel(Base):
    __tablename__ = "movimientos"
    __table_args__ = (
        CheckConstraint("monto > 0", name="ck_movimiento_monto_positivo"),
        Index("ix_movimientos_cuenta_fecha", "cuenta_id", "creado_en"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    cuenta_id: Mapped[int] = mapped_column(
        ForeignKey("cuentas.id", ondelete="CASCADE"), nullable=False
    )
    tipo: Mapped[str] = mapped_column(String(10), nullable=False)
    monto: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    saldo_resultante: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    descripcion: Mapped[str] = mapped_column(String(255), nullable=False)
    referencia: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    cuenta: Mapped[CuentaModel] = relationship(back_populates="movimientos")
