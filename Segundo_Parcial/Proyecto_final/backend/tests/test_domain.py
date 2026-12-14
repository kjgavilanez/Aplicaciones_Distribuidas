"""Pruebas unitarias del dominio (sin Docker ni base de datos).

Ejecutar dentro del contenedor:
    docker compose exec backend pytest
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.application.validators import ValidadorTransferencia
from app.domain.comprobantes import ComprobanteContable, ComprobanteDigital
from app.domain.entities import (
    Cuenta,
    DatosComprobante,
    FormatoComprobante,
    TipoTransferencia,
)
from app.domain.exceptions import (
    MismaCuentaError,
    MonedaIncompatibleError,
    MontoInvalidoError,
    SaldoInsuficienteError,
)
from app.domain.strategies import (
    CATALOGO_ESTRATEGIAS,
    TransferenciaInterbancaria,
    TransferenciaInterna,
    obtener_estrategia,
)


def cuenta(id_: int, numero: str, saldo: str = "1000.00", moneda: str = "USD", user: str = "u") -> Cuenta:
    return Cuenta(
        id=id_,
        numero_cuenta=numero,
        propietario_username=user,
        propietario_nombre="Titular Demo",
        saldo=Decimal(saldo),
        moneda=moneda,
    )


def test_estrategia_interna_no_cobra_comision() -> None:
    estrategia = TransferenciaInterna()
    assert estrategia.calcular_comision(Decimal("100.00")) == Decimal("0.00")
    assert estrategia.calcular_total_debitado(Decimal("100.00")) == Decimal("100.00")


def test_estrategia_interbancaria_aplica_porcentaje_mas_fijo() -> None:
    estrategia = TransferenciaInterbancaria()
    # 1.5% de 200 = 3.00 + 0.50 = 3.50
    assert estrategia.calcular_comision(Decimal("200.00")) == Decimal("3.50")
    assert estrategia.calcular_total_debitado(Decimal("200.00")) == Decimal("203.50")


def test_catalogo_es_extensible_y_resuelve_por_enum() -> None:
    assert set(CATALOGO_ESTRATEGIAS) == {
        TipoTransferencia.INTERNA,
        TipoTransferencia.INTERBANCARIA,
    }
    assert isinstance(obtener_estrategia(TipoTransferencia.INTERNA), TransferenciaInterna)


def test_validador_rechaza_misma_cuenta() -> None:
    validador = ValidadorTransferencia()
    origen = cuenta(1, "ESPE-0001")
    with pytest.raises(MismaCuentaError):
        validador.validar_solicitud(origen, origen, Decimal("10.00"))


def test_validador_rechaza_moneda_distinta() -> None:
    validador = ValidadorTransferencia()
    with pytest.raises(MonedaIncompatibleError):
        validador.validar_solicitud(
            cuenta(1, "ESPE-0001"), cuenta(2, "ESPE-0002", moneda="EUR"), Decimal("10.00")
        )


def test_validador_rechaza_tres_decimales() -> None:
    validador = ValidadorTransferencia()
    with pytest.raises(MontoInvalidoError):
        validador.validar_solicitud(
            cuenta(1, "ESPE-0001"), cuenta(2, "ESPE-0002"), Decimal("10.001")
        )


def test_validador_rechaza_saldo_insuficiente() -> None:
    validador = ValidadorTransferencia()
    origen = cuenta(1, "ESPE-0001", saldo="50.00")
    with pytest.raises(SaldoInsuficienteError):
        validador.validar_saldo(origen, Decimal("50.01"))


def _datos(formato: FormatoComprobante) -> DatosComprobante:
    return DatosComprobante(
        folio="TRX-TEST0001",
        referencia="ref-test",
        fecha=datetime.now(timezone.utc),
        tipo_transferencia=TipoTransferencia.INTERBANCARIA,
        formato=formato,
        origen_numero="ESPE-0001",
        origen_titular="Ana Torres",
        destino_numero="ESPE-0002",
        destino_titular="Luis Vega",
        monto=Decimal("200.00"),
        comision=Decimal("3.50"),
        total_debitado=Decimal("203.50"),
        moneda="USD",
        saldo_origen_resultante=Decimal("796.50"),
        descripcion="Demo LSP",
    )


def test_comprobantes_son_intercambiables_lsp() -> None:
    digital = ComprobanteDigital().emitir(_datos(FormatoComprobante.DIGITAL))
    contable = ComprobanteContable().emitir(_datos(FormatoComprobante.CONTABLE))

    claves_comunes = {"folio", "monto", "comision", "total_debitado", "estado", "cuenta_origen"}
    assert claves_comunes.issubset(digital)
    assert claves_comunes.issubset(contable)
    assert digital["estado"] == contable["estado"] == "COMPLETADO"
    assert digital["asientos"] == []
    assert len(contable["asientos"]) == 3
    assert contable["total_debe"] == "203.50"
    assert contable["total_haber"] == "203.50"
