"""Configuración central tipada (12-factor).

Todas las variables tienen valores por defecto funcionales para Docker Compose;
en producción se sobreescriben con variables de entorno o un `.env`.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "NovaPay - API de Transferencias"
    app_version: str = "1.0.0"
    environment: str = "demo"
    log_level: str = "INFO"

    # PostgreSQL
    database_url: str = "postgresql+psycopg://fintech:fintech@db:5432/fintech"

    # Keycloak
    keycloak_issuer: str = "http://localhost:8080/realms/fintech"
    keycloak_jwks_url: str = (
        "http://keycloak:8080/realms/fintech/protocol/openid-connect/certs"
    )
    keycloak_audience: str = "fintech-api"

    # Observabilidad
    otel_enabled: bool = True
    otel_exporter_endpoint: str = "http://otel-collector:4318/v1/traces"
    otel_service_name: str = "fintech-backend"
    loki_enabled: bool = True
    loki_url: str = "http://loki:3100/loki/api/v1/push"

    # HTTP
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    @property
    def cors_origins_list(self) -> list[str]:
        return [origen.strip() for origen in self.cors_origins.split(",") if origen.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
