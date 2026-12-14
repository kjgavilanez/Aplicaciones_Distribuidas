"""Configuracion central de la API a partir de variables de entorno."""

import os

# URL interna de Keycloak. Dentro de Docker se resuelve por el nombre del servicio.
KEYCLOAK_URL = os.getenv("KEYCLOAK_URL", "http://keycloak:8080").rstrip("/")
KEYCLOAK_REALM = os.getenv("KEYCLOAK_REALM", "demo-realm")
KEYCLOAK_CLIENT_ID = os.getenv("KEYCLOAK_CLIENT_ID", "api-cli")

# Emisor esperado dentro de los tokens y endpoint JWKS para validar la firma.
ISSUER = f"{KEYCLOAK_URL}/realms/{KEYCLOAK_REALM}"
JWKS_URL = f"{ISSUER}/protocol/openid-connect/certs"

# Keycloak firma los access tokens con RS256.
ALGORITMOS = ["RS256"]
