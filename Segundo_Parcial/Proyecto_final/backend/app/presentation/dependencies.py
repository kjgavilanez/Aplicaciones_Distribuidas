"""Composition root: aquí se ensamblan abstracciones con implementaciones.

# [SOLID - D] Los routers piden `TransferenciaService`; FastAPI resuelve sus
# dependencias abstractas con `Depends()`. Cambiar PostgreSQL por otro motor o
# Keycloak por otro IdP solo requiere cambiar estas factorías.
"""

from __future__ import annotations

from functools import lru_cache

from fastapi import Depends, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.application.consulta_service import ConsultaService
from app.application.transferencia_service import TransferenciaService
from app.application.validators import ValidadorTransferencia
from app.config import get_settings
from app.domain.comprobantes import (
    ComprobanteContable,
    ComprobanteDigital,
    ComprobanteTransaccion,
)
from app.domain.entities import FormatoComprobante, TipoTransferencia, UsuarioAutenticado
from app.domain.exceptions import TokenInvalidoError
from app.domain.interfaces import IEscrituraMovimiento, ILecturaCuenta, ILecturaMovimiento
from app.domain.strategies import EstrategiaTransferencia, obtener_estrategia
from app.infrastructure.database import get_session_factory
from app.infrastructure.keycloak_client import KeycloakTokenValidator
from app.infrastructure.repositories import (
    SqlAlchemyCuentaQueryRepository,
    SqlAlchemyMovimientoCommandRepository,
)

bearer_scheme = HTTPBearer(
    auto_error=False,
    description="JWT de Keycloak. Obtenerlo en POST /realms/fintech/protocol/openid-connect/token",
)


# [SOLID - D] Factoría del validador concreto; el resto solo ve IValidadorToken.
@lru_cache
def get_token_validator() -> KeycloakTokenValidator:
    return KeycloakTokenValidator(get_settings())


# [AUTENTICACIÓN] Exige Bearer y delega la validación en IValidadorToken.
def get_current_user(
    credenciales: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    validador: KeycloakTokenValidator = Depends(get_token_validator),
) -> UsuarioAutenticado:
    if credenciales is None or credenciales.scheme.lower() != "bearer":
        raise TokenInvalidoError("Falta el encabezado Authorization: Bearer <token>.")
    return validador.validar(credenciales.credentials)


# [SOLID - D] Factory: los servicios reciben la interfaz, no esta clase concreta.
def get_cuenta_query_repository():
    return SqlAlchemyCuentaQueryRepository(get_session_factory())


def get_movimiento_command_repository():
    return SqlAlchemyMovimientoCommandRepository(get_session_factory())


# [SOLID - O] Selecciona la estrategia concreta sin modificar el servicio.
def get_estrategia_inyectada(
    tipo_transferencia: TipoTransferencia = Query(
        default=TipoTransferencia.INTERNA,
        description="INTERNA (sin comisión) o INTERBANCARIA (1.5% + USD 0.50).",
    ),
) -> EstrategiaTransferencia:
    return obtener_estrategia(tipo_transferencia)


def get_comprobante_inyectado(
    formato_comprobante: FormatoComprobante = Query(
        default=FormatoComprobante.DIGITAL,
        description="digital (cliente) o contable (asientos de partida doble).",
    ),
) -> ComprobanteTransaccion:
    # [SOLID - L] Aquí se aplica Liskov: el servicio recibe la clase base y
    # cualquiera de las dos subclases funciona igual; no hay `if` en el servicio.
    return ComprobanteContable() if formato_comprobante is FormatoComprobante.CONTABLE else ComprobanteDigital()


def get_validador_transferencia() -> ValidadorTransferencia:
    return ValidadorTransferencia()


# [SOLID - D] Composition root: inyecta las 5 abstracciones que pide el servicio.
def get_transferencia_service(
    lectura: ILecturaCuenta = Depends(get_cuenta_query_repository),
    escritura: IEscrituraMovimiento = Depends(get_movimiento_command_repository),
    estrategia: EstrategiaTransferencia = Depends(get_estrategia_inyectada),
    comprobante: ComprobanteTransaccion = Depends(get_comprobante_inyectado),
    validador: ValidadorTransferencia = Depends(get_validador_transferencia),
) -> TransferenciaService:
    return TransferenciaService(
        lectura_cuentas=lectura,
        escritura_movimientos=escritura,
        estrategia=estrategia,
        comprobante=comprobante,
        validador=validador,
    )


def get_consulta_service(
    lectura_cuentas: ILecturaCuenta = Depends(get_cuenta_query_repository),
    lectura_movimientos: ILecturaMovimiento = Depends(get_cuenta_query_repository),
) -> ConsultaService:
    return ConsultaService(
        lectura_cuentas=lectura_cuentas,
        lectura_movimientos=lectura_movimientos,
    )
