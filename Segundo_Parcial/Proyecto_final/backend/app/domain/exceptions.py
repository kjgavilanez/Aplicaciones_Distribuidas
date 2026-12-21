"""Excepciones de negocio del dominio.

# [SOLID - S] Este módulo solo define errores de negocio: no conoce FastAPI,
# ni SQLAlchemy, ni Keycloak. La capa de presentación los traduce a HTTP.

Cada excepción declara su `codigo` estable (para el frontend) y el
`status_code` HTTP sugerido. El dominio no importa FastAPI: es un número
entero, una decisión de contrato, no una dependencia técnica.
"""

from __future__ import annotations

from typing import Any


# [SOLID - S] Error de negocio puro: no conoce FastAPI, SQLAlchemy ni Keycloak.
class ErrorDominio(Exception):
    """Raíz de todos los errores de negocio controlados."""

    codigo: str = "ERROR_DOMINIO"
    status_code: int = 500
    mensaje_por_defecto: str = "Ocurrió un error de negocio."

    def __init__(self, mensaje: str | None = None, *, detalle: Any = None) -> None:
        self.mensaje = mensaje or self.mensaje_por_defecto
        self.detalle = detalle
        super().__init__(self.mensaje)

    def a_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"codigo": self.codigo, "mensaje": self.mensaje}
        if self.detalle is not None:
            payload["detalle"] = self.detalle
        return payload


class SaldoInsuficienteError(ErrorDominio):
    codigo = "SALDO_INSUFICIENTE"
    status_code = 400
    mensaje_por_defecto = "La cuenta origen no tiene saldo suficiente para cubrir el monto y la comisión."


class CuentaNoEncontradaError(ErrorDominio):
    codigo = "CUENTA_NO_ENCONTRADA"
    status_code = 404
    mensaje_por_defecto = "La cuenta solicitada no existe."


class MismaCuentaError(ErrorDominio):
    codigo = "MISMA_CUENTA"
    status_code = 422
    mensaje_por_defecto = "La cuenta origen y la cuenta destino no pueden ser la misma."


class MontoInvalidoError(ErrorDominio):
    codigo = "MONTO_INVALIDO"
    status_code = 422
    mensaje_por_defecto = "El monto debe ser mayor a cero y tener como máximo dos decimales."


class MonedaIncompatibleError(ErrorDominio):
    codigo = "MONEDA_INCOMPATIBLE"
    status_code = 400
    mensaje_por_defecto = "Las cuentas origen y destino no manejan la misma moneda."


# [ACID - A] Se lanza dentro de la transacción para forzar el ROLLBACK.
class FalloTransaccionError(ErrorDominio):
    """Fallo inducido para demostrar el ROLLBACK de PostgreSQL (ACID)."""

    codigo = "FALLO_TRANSACCION_SIMULADO"
    status_code = 500
    mensaje_por_defecto = (
        "Fallo simulado después de debitar la cuenta origen. "
        "PostgreSQL debe ejecutar ROLLBACK y devolver el dinero."
    )


# [AUTENTICACIÓN] El handler global lo traduce a HTTP 401.
class TokenInvalidoError(ErrorDominio):
    codigo = "TOKEN_INVALIDO"
    status_code = 401
    mensaje_por_defecto = "Token de acceso ausente, expirado o inválido."


class EstrategiaNoSoportadaError(ErrorDominio):
    codigo = "ESTRATEGIA_NO_SOPORTADA"
    status_code = 422
    mensaje_por_defecto = "El tipo de transferencia solicitado no está soportado."
