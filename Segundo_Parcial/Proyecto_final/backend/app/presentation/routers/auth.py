"""Router de autenticación / identidad."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.application.consulta_service import ConsultaService
from app.domain.entities import UsuarioAutenticado
from app.presentation.dependencies import get_consulta_service, get_current_user
from app.presentation.schemas import CuentaResponse, PerfilResponse, UsuarioResponse

router = APIRouter(prefix="/api/v1/auth", tags=["Autenticación"])


@router.get(
    "/me",
    response_model=PerfilResponse,
    summary="Perfil autenticado y cuenta bancaria asociada",
    responses={401: {"description": "Token ausente, expirado o inválido"}},
)
# [AUTENTICACIÓN] /me solo responde con un JWT válido.
def mi_perfil(
    usuario: UsuarioAutenticado = Depends(get_current_user),
    consulta: ConsultaService = Depends(get_consulta_service),
) -> PerfilResponse:
    cuenta = consulta.obtener_cuenta(usuario.username)
    return PerfilResponse(
        usuario=UsuarioResponse(
            username=usuario.username,
            email=usuario.email,
            nombre=usuario.nombre,
            roles=list(usuario.roles),
        ),
        cuenta=CuentaResponse.model_validate(cuenta),
    )
