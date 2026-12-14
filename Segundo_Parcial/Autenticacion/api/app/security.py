"""Validacion de tokens JWT emitidos por Keycloak mediante JWKS."""

from typing import Any

import jwt
from fastapi import HTTPException, status
from jwt import PyJWKClient

from . import config

# El cliente JWKS cachea las claves publicas para no descargarlas en cada peticion.
_jwks_client = PyJWKClient(config.JWKS_URL, cache_keys=True)


def _error_401(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def validar_token(token: str) -> dict[str, Any]:
    """Valida la firma, el emisor y la vigencia del access token.

    Devuelve el payload (claims) si el token es valido. En caso contrario
    lanza una HTTPException 401 con un mensaje descriptivo.
    """
    try:
        signing_key = _jwks_client.get_signing_key_from_jwt(token)
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=config.ALGORITMOS,
            issuer=config.ISSUER,
            options={"verify_aud": False},
            leeway=30,
        )
    except jwt.PyJWKClientError as exc:
        raise _error_401(f"No se pudo obtener la clave publica de Keycloak: {exc}") from exc
    except jwt.ExpiredSignatureError as exc:
        raise _error_401("El token ha expirado") from exc
    except jwt.InvalidIssuerError as exc:
        raise _error_401("El emisor del token no es el esperado") from exc
    except jwt.InvalidTokenError as exc:
        raise _error_401(f"Token JWT invalido: {exc}") from exc

    # El access token debe haber sido emitido para nuestro cliente.
    if payload.get("azp") != config.KEYCLOAK_CLIENT_ID:
        raise _error_401("El token no fue emitido para el cliente autorizado")

    # Keycloak marca los access tokens con typ "Bearer"; los ID tokens con "ID".
    tipo = payload.get("typ")
    if tipo is not None and tipo != "Bearer":
        raise _error_401("El token recibido no es un access token")

    return payload


def obtener_roles(payload: dict[str, Any]) -> list[str]:
    """Extrae los roles de realm incluidos por Keycloak en el token."""
    realm_access = payload.get("realm_access") or {}
    roles = realm_access.get("roles") or []
    return [rol for rol in roles if isinstance(rol, str)]
