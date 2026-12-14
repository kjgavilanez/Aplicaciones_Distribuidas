"""API REST protegida con tokens JWT emitidos por Keycloak.
"""

from typing import Any

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from . import config
from .security import obtener_roles, validar_token

app = FastAPI(
    title="API protegida con Keycloak",
    description=(
        "API REST en FastAPI que valida access tokens JWT de Keycloak "
        "(OAuth 2.0 / OpenID Connect) y autoriza segun roles de realm."
    ),
    version="1.0.0",
)

# auto_error=False permite devolver un 401 personalizado y con cabecera WWW-Authenticate.
esquema_bearer = HTTPBearer(auto_error=False, description="Access token JWT de Keycloak")


def obtener_payload(
    credenciales: HTTPAuthorizationCredentials | None = Depends(esquema_bearer),
) -> dict[str, Any]:
    """Dependencia que valida el token del encabezado Authorization: Bearer <token>."""
    if credenciales is None or not credenciales.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Falta el encabezado Authorization con el access token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if credenciales.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="El esquema de autenticacion debe ser Bearer",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return validar_token(credenciales.credentials)


def requerir_roles(*roles_permitidos: str):
    """Fabrica de dependencias que exige al menos uno de los roles indicados."""

    def verificar_roles(payload: dict[str, Any] = Depends(obtener_payload)) -> dict[str, Any]:
        roles_actuales = set(obtener_roles(payload))
        if not roles_actuales.intersection(roles_permitidos):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "No tienes permisos para acceder a este recurso. "
                    f"Roles requeridos: {', '.join(roles_permitidos)}"
                ),
            )
        return payload

    return verificar_roles


@app.get("/", tags=["General"], summary="Informacion del servicio")
def inicio() -> dict[str, Any]:
    return {
        "servicio": "API protegida con Keycloak",
        "version": "1.0.0",
        "documentacion": "/docs",
        "realm": config.KEYCLOAK_REALM,
        "endpoints": {
            "publico": "/publico",
            "perfil": "/perfil",
            "admin": "/admin",
        },
    }


@app.get("/publico", tags=["Publico"], summary="Ruta sin autenticacion")
def ruta_publica() -> dict[str, Any]:
    return {
        "mensaje": "Bienvenido. Esta ruta es publica y no requiere token.",
        "autenticado": False,
    }


@app.get("/perfil", tags=["Protegido"], summary="Perfil del usuario autenticado")
def ruta_perfil(
    payload: dict[str, Any] = Depends(requerir_roles("usuario", "admin")),
) -> dict[str, Any]:
    return {
        "mensaje": "Acceso concedido al perfil del usuario.",
        "usuario": payload.get("preferred_username"),
        "nombre": payload.get("name"),
        "correo": payload.get("email"),
        "roles": obtener_roles(payload),
        "cliente": payload.get("azp"),
        "emitido_por": payload.get("iss"),
    }


@app.get("/admin", tags=["Administracion"], summary="Ruta exclusiva para administradores")
def ruta_admin(
    payload: dict[str, Any] = Depends(requerir_roles("admin")),
) -> dict[str, Any]:
    return {
        "mensaje": "Acceso concedido al area de administracion.",
        "administrador": payload.get("preferred_username"),
        "roles": obtener_roles(payload),
        "detalle": "Solo los usuarios con el rol 'admin' pueden ver esta respuesta.",
    }
