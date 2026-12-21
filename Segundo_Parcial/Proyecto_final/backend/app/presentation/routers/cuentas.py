"""Router de cuentas y movimientos (solo lectura).

# [SOLID - I] Este router usa ConsultaService, que solo depende de interfaces
# de lectura. No existe forma de mutar saldos desde aquí.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.application.consulta_service import ConsultaService
from app.domain.entities import UsuarioAutenticado
from app.presentation.dependencies import get_consulta_service, get_current_user
from app.presentation.schemas import CuentaResponse, MovimientoResponse

router = APIRouter(prefix="/api/v1/cuentas", tags=["Cuentas"])


@router.get(
    "/mi-cuenta",
    response_model=CuentaResponse,
    summary="Saldo y datos de la cuenta del usuario autenticado",
    responses={401: {"description": "No autenticado"}, 404: {"description": "Cuenta no encontrada"}},
)
def mi_cuenta(
    # [AUTENTICACIÓN] Saldo/historial solo del usuario dueño del token.
    usuario: UsuarioAutenticado = Depends(get_current_user),
    # [SOLID - I] ConsultaService solo expone operaciones de lectura.
    consulta: ConsultaService = Depends(get_consulta_service),
) -> CuentaResponse:
    return CuentaResponse.model_validate(consulta.obtener_cuenta(usuario.username))


@router.get(
    "/mi-cuenta/movimientos",
    response_model=list[MovimientoResponse],
    summary="Historial de movimientos de la cuenta autenticada",
)
def mis_movimientos(
    limite: int = Query(default=20, ge=1, le=100),
    # [AUTENTICACIÓN] Saldo/historial solo del usuario dueño del token.
    usuario: UsuarioAutenticado = Depends(get_current_user),
    # [SOLID - I] ConsultaService solo expone operaciones de lectura.
    consulta: ConsultaService = Depends(get_consulta_service),
) -> list[MovimientoResponse]:
    movimientos = consulta.listar_movimientos(usuario.username, limite)
    return [MovimientoResponse.model_validate(m) for m in movimientos]
