"""Esquemas Pydantic de entrada/salida (contrato HTTP).

# [SOLID - S] Los DTO HTTP viven en presentación. No se filtran al dominio.
La validación de FORMATO (gt=0, decimales, longitudes) ocurre aquí; la de
NEGOCIO ocurre en ValidadorTransferencia; la de INTEGRIDAD en PostgreSQL.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.entities import FormatoComprobante, TipoMovimiento, TipoTransferencia


class UsuarioResponse(BaseModel):
    username: str
    email: str | None = None
    nombre: str | None = None
    roles: list[str] = Field(default_factory=list)


class CuentaResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    numero_cuenta: str
    propietario_username: str
    propietario_nombre: str
    saldo: Decimal
    moneda: str
    creado_en: datetime | None = None


class MovimientoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    cuenta_id: int
    tipo: TipoMovimiento
    monto: Decimal
    saldo_resultante: Decimal
    descripcion: str
    referencia: str
    creado_en: datetime


class PerfilResponse(BaseModel):
    usuario: UsuarioResponse
    cuenta: CuentaResponse


# [ACID - C] Validación de formato: gt=0 y 2 decimales antes de tocar la BD.
class TransferenciaRequest(BaseModel):
    cuenta_destino: str = Field(min_length=6, max_length=24, examples=["ESPE-0002"])
    monto: Decimal = Field(gt=0, max_digits=14, decimal_places=2, examples=["125.50"])
    descripcion: str = Field(default="", max_length=140, examples=["Pago de almuerzo"])
    simular_fallo_destino: bool = Field(
        default=False,
        description="Si es true, debita el origen y falla antes de acreditar el destino (demo ROLLBACK).",
    )


class AsientoResponse(BaseModel):
    cuenta: str
    debe: Decimal
    haber: Decimal


class ComprobanteResponse(BaseModel):
    folio: str
    referencia: str
    fecha: datetime
    tipo_transferencia: TipoTransferencia
    formato: FormatoComprobante
    estado: str
    cuenta_origen: dict
    cuenta_destino: dict
    monto: Decimal
    comision: Decimal
    total_debitado: Decimal
    moneda: str
    saldo_origen_resultante: Decimal
    descripcion: str
    leyenda: str | None = None
    canal: str | None = None
    asientos: list[AsientoResponse] = Field(default_factory=list)
    total_debe: Decimal | None = None
    total_haber: Decimal | None = None


# [OBSERVABILIDAD - CORRELACIÓN] El contrato de error incluye trace_id.
class ErrorResponse(BaseModel):
    error: str
    mensaje: str
    trace_id: str | None = None
    detalle: object | None = None


class SaludResponse(BaseModel):
    status: str
    database: str
    servicio: str
    version: str
    environment: str
