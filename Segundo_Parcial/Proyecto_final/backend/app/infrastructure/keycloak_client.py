"""Validador de tokens emitidos por Keycloak.

# [SOLID - D] Implementa IValidadorToken (definida en el dominio). La app no
# sabe si los tokens vienen de Keycloak, Auth0 o un emisor propio.

Valida localmente con JWKS (clave pública rotativa) para no llamar a Keycloak
en cada request: firma RS256, expiración, issuer y audiencia.
"""

from __future__ import annotations

import logging
import threading

import jwt
from jwt import PyJWKClient

from app.config import Settings
from app.domain.entities import UsuarioAutenticado
from app.domain.exceptions import TokenInvalidoError

logger = logging.getLogger("fintech.auth")


# [SOLID - D] Implementa IValidadorToken: el backend no depende de Keycloak.
# [AUTENTICACIÓN] Verifica tokens de Keycloak; podría validar otro IdP sin cambiar la app.
class KeycloakTokenValidator:
    def __init__(self, settings: Settings) -> None:
        self._issuer = settings.keycloak_issuer.rstrip("/")
        self._audience = settings.keycloak_audience
        self._jwks_url = settings.keycloak_jwks_url
        self._lock = threading.Lock()
        self._jwks_client: PyJWKClient | None = None

    # [AUTENTICACIÓN] JWKS cacheado: evita llamar a Keycloak en cada request.
    def _obtener_cliente(self, renovar: bool = False) -> PyJWKClient:
        with self._lock:
            if self._jwks_client is None or renovar:
                self._jwks_client = PyJWKClient(
                    self._jwks_url,
                    cache_keys=True,
                    lifespan=300,
                    timeout=10,
                )
            return self._jwks_client

    # [AUTENTICACIÓN] Punto de entrada: token -> usuario validado o TokenInvalidoError.
    def validar(self, token: str) -> UsuarioAutenticado:
        if not token or not token.strip():
            raise TokenInvalidoError("No se recibió un Bearer token.")

        payload = self._decodificar(token)
        username = payload.get("preferred_username") or payload.get("email")
        if not username:
            raise TokenInvalidoError("El token no contiene preferred_username.")

        roles = tuple(payload.get("realm_access", {}).get("roles", []))
        nombre = " ".join(
            parte for parte in [payload.get("given_name"), payload.get("family_name")] if parte
        ) or payload.get("name")

        return UsuarioAutenticado(
            username=str(username),
            email=payload.get("email"),
            nombre=nombre,
            roles=roles,
        )

    def _decodificar(self, token: str) -> dict:
        # Autenticación: se valida localmente firma RS256, issuer, audience y
        # expiración con la clave pública del JWKS (sin llamar a Keycloak por
        # cada request). Reintento único si Keycloak rotó claves o arrancó tarde.
        for intento in (1, 2):
            try:
                cliente = self._obtener_cliente(renovar=intento == 2)
                signing_key = cliente.get_signing_key_from_jwt(token)
                # [AUTENTICACIÓN] Verificación real: firma RS256, issuer, audience y expiración.
                return jwt.decode(
                    token,
                    signing_key.key,
                    algorithms=["RS256"],
                    audience=self._audience,
                    issuer=self._issuer,
                    leeway=10,
                    options={"require": ["exp", "iat", "iss", "aud"]},
                )
            except jwt.PyJWTError as exc:
                logger.warning("JWT inválido (intento %s): %s", intento, exc)
                if intento == 2:
                    raise TokenInvalidoError(f"Token rechazado: {exc}") from exc
            except Exception as exc:  # JWKS inaccesible, timeout, etc.
                logger.warning("No se pudo validar el token (intento %s): %s", intento, exc)
                if intento == 2:
                    raise TokenInvalidoError(
                        "No fue posible validar el token contra el servidor de identidad."
                    ) from exc

        raise TokenInvalidoError("Token inválido.")
